"""大模型调用封装。

把「请求参数如何构造」和「如何调用客户端」收拢在这一层，
命令行入口与 Agent 只关心业务流程，替换模型服务或调整容错细节时改动集中在此。

稳定性策略（对普通对话、流式对话、Agent 全部生效）：

1. 每次请求都带 ``llm_timeout``，模型服务卡住时不会无限等待；
2. 超时、连接失败、限流与 5xx 按 ``llm_max_retries`` 重试，间隔线性退避；
3. 重试后仍失败且配置了 ``fallback_model`` 时，自动换备用模型再试一轮；
4. 全部失败才抛 ``ModelCallError``，由接口层统一转成 502。

流式请求只在「还没吐出任何文字」时才重试或降级，已经输出的内容不会被重复或截断。
"""

import time
from collections.abc import Iterator
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from chatbot.core.config import Settings

# 这些异常属于「换个时间/换个模型可能成功」的临时故障，值得重试
RETRYABLE_ERRORS = (APITimeoutError, APIConnectionError, RateLimitError, InternalServerError)


class ModelCallError(RuntimeError):
    """主模型与备用模型都不可用时抛出，由接口层转换为 502。"""


def create_client(base_url: str, api_key: str, timeout: float = 60.0) -> OpenAI:
    """创建 OpenAI 兼容客户端（DeepSeek、ModelScope 等同源接口均可直接使用）。

    由调用方负责缓存同一个客户端，从而复用连接池；超时设置避免服务端卡住时无限等待。
    """
    return OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)


def build_request_params(
    messages: list[dict[str, Any]],
    settings: Settings,
    stream: bool = True,
    model: str | None = None,
) -> dict[str, Any]:
    """构造 chat.completions 请求参数，模型名、温度、超时与是否流式全部来自约定。"""
    return {
        "model": model or settings.model,
        "temperature": settings.temperature,
        "messages": messages,
        "stream": stream,
        "timeout": settings.llm_timeout,
    }


def _model_candidates(settings: Settings) -> list[str]:
    """按优先级返回可用模型：主模型在前，配置了备用模型时追加。"""
    models = [settings.model]
    fallback = (settings.fallback_model or "").strip()
    if fallback and fallback not in models:
        models.append(fallback)
    return models


def _wait_before_retry(settings: Settings, attempt: int) -> None:
    """第 attempt 次重试前等待，退避时间随次数线性增长。"""
    delay = settings.llm_retry_backoff * attempt
    if delay > 0:
        time.sleep(delay)


def complete(
    client: OpenAI,
    messages: list[dict[str, Any]],
    settings: Settings,
    tools: list[dict[str, Any]] | None = None,
) -> Any:
    """非流式请求：带超时、重试与备用模型降级，供普通对话与 Agent 决策轮使用。"""
    last_error: Exception | None = None
    attempts = settings.llm_max_retries + 1

    for model in _model_candidates(settings):
        for attempt in range(1, attempts + 1):
            try:
                params = build_request_params(messages, settings, stream=False, model=model)
                if tools:
                    params["tools"] = tools
                    params["tool_choice"] = "auto"
                return client.chat.completions.create(**params)
            except Exception as exc:  # noqa: BLE001 - 需要区分可重试与不可重试
                last_error = exc
                if not isinstance(exc, RETRYABLE_ERRORS):
                    raise
                if attempt < attempts:
                    _wait_before_retry(settings, attempt)

    raise ModelCallError(f"模型调用失败（已重试并尝试备用模型）：{last_error}") from last_error


def stream(
    client: OpenAI,
    messages: list[dict[str, Any]],
    settings: Settings,
    tools: list[dict[str, Any]] | None = None,
) -> Iterator[str]:
    """流式请求：逐段产出增量文本；未输出内容前允许重试与降级。"""
    last_error: Exception | None = None
    attempts = settings.llm_max_retries + 1

    for model in _model_candidates(settings):
        for attempt in range(1, attempts + 1):
            started = False
            try:
                params = build_request_params(messages, settings, stream=True, model=model)
                if tools:
                    params["tools"] = tools
                    params["tool_choice"] = "auto"
                for chunk in client.chat.completions.create(**params):
                    if not chunk.choices:  # 部分服务会发只带 usage 的空 chunk
                        continue
                    content = chunk.choices[0].delta.content
                    if content:
                        started = True
                        yield content
                return
            except Exception as exc:  # noqa: BLE001 - 需要判断是否已开始输出
                last_error = exc
                # 已经开始输出再重试会造成内容重复，直接结束
                if started or not isinstance(exc, RETRYABLE_ERRORS):
                    raise
                if attempt < attempts:
                    _wait_before_retry(settings, attempt)

    raise ModelCallError(f"模型调用失败（已重试并尝试备用模型）：{last_error}") from last_error


def chat_reply(
    client: OpenAI, messages: list[dict[str, Any]], settings: Settings
) -> str:
    """发起非流式请求，一次性取回完整回复。"""
    response = complete(client, messages, settings)
    return response.choices[0].message.content or ""


def stream_reply(
    client: OpenAI, messages: list[dict[str, Any]], settings: Settings
) -> Iterator[str]:
    """发起流式请求，按到达顺序逐段产出增量文本。"""
    yield from stream(client, messages, settings)


WORD_EXPLAIN_PROMPT = (
    "你是一位英语老师。请用中文讲解用户给出的英语单词："
    "先给出词性与中文释义，再用该单词造一个英文例句并附中文翻译。回答控制在 5 行以内。"
)


def word_explain_messages(word: str) -> list[dict[str, str]]:
    """构造「单词讲解」学习功能的请求消息。"""
    return [
        {"role": "system", "content": WORD_EXPLAIN_PROMPT},
        {"role": "user", "content": f"请讲解这个单词：{word}"},
    ]
