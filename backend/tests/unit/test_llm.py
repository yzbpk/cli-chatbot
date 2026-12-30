"""llm.py 离线单元测试：请求参数、流式拼接、超时重试与备用模型降级。"""

import os
from types import SimpleNamespace

import httpx2
import pytest
from openai import APIConnectionError, APITimeoutError, OpenAIError

from chatbot.core.config import Settings, get_settings
from chatbot.services.llm import (
    ModelCallError,
    build_request_params,
    complete,
    stream_reply,
)

REQUEST = httpx2.Request("POST", "https://llm.example/v1/chat/completions")


class FakeCompletions:
    """记录调用参数并原样返回预置的 chunk 序列。"""

    def __init__(self, chunks):
        self.chunks = chunks
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return iter(self.chunks)


class FakeClient:
    def __init__(self, chunks):
        self.chat = SimpleNamespace(completions=FakeCompletions(chunks))


def make_chunk(content):
    """构造与 OpenAI 流式响应同结构的最小 chunk。"""
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content))])


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.startswith("CHATBOT_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CHATBOT_API_KEY", "sk-test")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


def build_messages(settings):
    return [
        {"role": "system", "content": settings.system_prompt},
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好，有什么可以帮你？"},
        {"role": "user", "content": "再讲个笑话"},
    ]


def test_request_params_follow_settings(settings):
    messages = build_messages(settings)
    params = build_request_params(messages, settings)

    assert params["model"] == settings.model
    assert params["temperature"] == settings.temperature
    assert params["stream"] is True
    assert params["messages"] == messages


def test_stream_reply_sends_model_temperature_and_history(settings):
    messages = build_messages(settings)
    client = FakeClient([make_chunk("好的")])

    list(stream_reply(client, messages, settings))

    kwargs = client.chat.completions.calls[0]
    assert kwargs["model"] == settings.model
    assert kwargs["temperature"] == settings.temperature
    assert kwargs["stream"] is True
    assert kwargs["messages"][0] == {"role": "system", "content": settings.system_prompt}
    assert kwargs["messages"][-1] == {"role": "user", "content": "再讲个笑话"}


def test_stream_reply_yields_incremental_text(settings):
    messages = build_messages(settings)
    client = FakeClient([make_chunk("你"), make_chunk("好"), make_chunk(None)])

    pieces = list(stream_reply(client, messages, settings))

    assert pieces == ["你", "好"]
    assert "".join(pieces) == "你好"


def make_settings(**overrides) -> Settings:
    """构造不读环境的配置；退避时间清零，测试里不真的等待。"""
    params = {"api_key": "sk-test", "llm_retry_backoff": 0.0}
    params.update(overrides)
    return Settings(**params)


class FlakyClient:
    """前 ``failures`` 次调用抛指定异常，之后返回固定回复。"""

    def __init__(self, failures: int, error=None, content: str = "好的") -> None:
        self.failures = failures
        self.error = error or APITimeoutError(request=REQUEST)
        self.content = content
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.failures > 0:
            self.failures -= 1
            raise self.error
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


class StreamClient:
    """流式假客户端：可指定前几次调用失败，或输出到第几段时断开。"""

    def __init__(self, failures: int = 0, chunks=("你", "好"), fail_after=None) -> None:
        self.failures = failures
        self.chunks = list(chunks)
        self.fail_after = fail_after
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.failures > 0:
            self.failures -= 1
            raise APITimeoutError(request=REQUEST)
        return self._stream()

    def _stream(self):
        for index, piece in enumerate(self.chunks):
            if self.fail_after is not None and index >= self.fail_after:
                raise APIConnectionError(request=REQUEST)
            yield make_chunk(piece)


def test_timeout_is_retried_then_succeeds():
    settings = make_settings(llm_max_retries=1)
    client = FlakyClient(failures=1)

    response = complete(client, build_messages(settings), settings)

    assert response.choices[0].message.content == "好的"
    assert len(client.calls) == 2
    # 每次请求都带超时，避免服务端卡住时界面无限等待
    assert client.calls[0]["timeout"] == settings.llm_timeout


def test_retry_falls_back_to_backup_model():
    settings = make_settings(
        model="primary-model", fallback_model="backup-model", llm_max_retries=1
    )
    client = FlakyClient(failures=2)  # 主模型重试一次仍失败，第三轮换备用模型

    complete(client, build_messages(settings), settings)

    assert [call["model"] for call in client.calls] == [
        "primary-model",
        "primary-model",
        "backup-model",
    ]


def test_all_attempts_failed_raises_model_call_error():
    settings = make_settings(fallback_model="backup-model", llm_max_retries=0)
    client = FlakyClient(failures=5)

    with pytest.raises(ModelCallError):
        complete(client, build_messages(settings), settings)

    assert [call["model"] for call in client.calls] == [settings.model, "backup-model"]


def test_non_retryable_error_is_raised_immediately():
    settings = make_settings(llm_max_retries=2)
    client = FlakyClient(failures=3, error=OpenAIError("参数错误"))

    with pytest.raises(OpenAIError):
        complete(client, build_messages(settings), settings)

    assert len(client.calls) == 1


def test_stream_retries_before_first_chunk():
    settings = make_settings(llm_max_retries=1)
    client = StreamClient(failures=1)

    pieces = list(stream_reply(client, build_messages(settings), settings))

    assert pieces == ["你", "好"]
    assert len(client.calls) == 2


def test_stream_does_not_retry_after_output():
    """已经吐出内容后再失败不能重试，否则用户会看到重复文字。"""
    settings = make_settings(llm_max_retries=2)
    client = StreamClient(chunks=("你", "好"), fail_after=1)

    pieces: list[str] = []
    with pytest.raises(APIConnectionError):
        for piece in stream_reply(client, build_messages(settings), settings):
            pieces.append(piece)

    assert pieces == ["你"]
    assert len(client.calls) == 1
