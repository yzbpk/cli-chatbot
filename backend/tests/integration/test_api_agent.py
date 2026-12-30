"""Agent 接口测试：工具调用、搜索降级、流式回答、502 错误与历史落库。"""

import json
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from chatbot.api.app import app, get_client
from chatbot.core.config import get_settings


def tool_call_message(query: str = "DeepSeek 新模型"):
    call = SimpleNamespace(
        id="call_1",
        function=SimpleNamespace(
            name="search_web",
            arguments=f'{{"query": "{query}", "count": 2}}',
        ),
    )
    return SimpleNamespace(content=None, tool_calls=[call])


def answer_message(text: str):
    return SimpleNamespace(content=text, tool_calls=None)


class ScriptedClient:
    """决策轮返回整条消息，流式轮把内容切成小块，覆盖「决策 + 流式回答」。"""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.calls: list[dict] = []
        self.last_text = ""
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            text = self.last_text
            return iter(
                [
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(content=text[index : index + 4])
                            )
                        ]
                    )
                    for index in range(0, len(text), 4)
                ]
            )
        if not self.script:
            raise OpenAIError("模型服务不可用")
        message = self.script.pop(0)
        if message.content:
            self.last_text = message.content
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def search_key(monkeypatch):
    """打开搜索工具：没有密钥时 Agent 不会暴露 search_web。"""
    monkeypatch.setenv("CHATBOT_SEARCH_API_KEY", "sk-search")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def scripted(api):
    """在 api 夹具基础上替换模型客户端，返回 (client, api)。"""
    client = ScriptedClient([])

    def install(script: list) -> ScriptedClient:
        client.script = list(script)
        app.dependency_overrides[get_client] = lambda: client
        return client

    yield install, api


def test_agent_returns_steps_sources_and_saves_history(scripted, monkeypatch, search_key):
    install, api = scripted
    client = install([tool_call_message(), answer_message("根据搜索结果，……")])

    def fake_search(query: str, count: int = 3):
        assert query == "DeepSeek 新模型"
        return [
            {"title": "官方文档", "url": "https://api-docs.deepseek.com", "summary": "文档"},
            {"title": "新闻", "url": "https://news.example", "summary": "新闻"},
        ]

    monkeypatch.setattr("chatbot.services.agent.search_web", fake_search)

    response = api.post("/agent", json={"session_id": "u1", "message": "最近有什么新模型？"})

    assert response.status_code == 200
    data = response.json()
    assert data["reply"] == "根据搜索结果，……"
    step = data["steps"][0]
    assert (step["type"], step["tool"], step["query"], step["count"]) == (
        "search",
        "search_web",
        "DeepSeek 新模型",
        2,
    )
    assert step["status"] == "ok"
    assert data["trace_id"]
    assert data["duration_ms"] >= 0
    assert [item["url"] for item in data["sources"]] == [
        "https://api-docs.deepseek.com",
        "https://news.example",
    ]
    # 第一次请求必须带工具定义，第二次请求必须带 tool 结果
    assert client.calls[0]["tools"][0]["function"]["name"] == "search_web"
    assert any(item["role"] == "tool" for item in client.calls[1]["messages"])

    history = api.get("/sessions/u1/messages").json()["messages"]
    assert history == [
        {"role": "user", "content": "最近有什么新模型？"},
        {"role": "assistant", "content": "根据搜索结果，……"},
    ]


def test_agent_degrades_when_search_fails(scripted, monkeypatch, search_key):
    install, api = scripted
    install([tool_call_message(), answer_message("搜索暂不可用，我先直接回答")])

    def broken_search(query: str, count: int = 3):
        raise RuntimeError("搜索超时")

    monkeypatch.setattr("chatbot.services.agent.search_web", broken_search)

    response = api.post("/agent", json={"session_id": "u2", "message": "今天天气"})

    assert response.status_code == 200
    data = response.json()
    assert data["reply"] == "搜索暂不可用，我先直接回答"
    assert data["steps"][0]["count"] == 0
    assert data["sources"] == []


def test_agent_model_failure_returns_502_without_history(scripted):
    install, api = scripted
    install([])

    response = api.post("/agent", json={"session_id": "u3", "message": "会失败"})

    assert response.status_code == 502
    assert "模型调用失败" in response.json()["detail"]
    # 失败的一轮不能留下半条历史
    assert api.get("/sessions/u3/messages").status_code == 404


def test_agent_empty_message_rejected(api):
    assert api.post("/agent", json={"session_id": "u4", "message": "   "}).status_code == 400


def test_agent_stream_emits_events_and_saves_history(scripted, monkeypatch, search_key):
    install, api = scripted
    install([tool_call_message(), answer_message("流式完成")])

    def fake_search(query: str, count: int = 3):
        return [{"title": "官方文档", "url": "https://docs.example", "summary": "文档"}]

    monkeypatch.setattr("chatbot.services.agent.search_web", fake_search)

    with api.stream(
        "POST", "/agent/stream", json={"session_id": "s1", "message": "查一下"}
    ) as response:
        assert response.status_code == 200
        events = [
            json.loads(line[6:])
            for line in response.iter_lines()
            if line.startswith("data: ")
        ]

    assert [event["event"] for event in events] == [
        "step_start",
        "step_end",
        "answer_delta",
        "done",
    ]
    assert events[1]["step"]["status"] == "ok"
    # answer_delta 逐段拼起来必须等于最终回答
    deltas = "".join(
        event["delta"] for event in events if event["event"] == "answer_delta"
    )
    assert deltas == "流式完成"
    assert events[-1]["reply"] == "流式完成"
    assert events[-1]["trace_id"]
    assert [item["url"] for item in events[-1]["sources"]] == ["https://docs.example"]

    history = api.get("/sessions/s1/messages").json()["messages"]
    assert history == [
        {"role": "user", "content": "查一下"},
        {"role": "assistant", "content": "流式完成"},
    ]


def test_agent_stream_error_event_leaves_no_history(scripted):
    install, api = scripted
    install([])

    with api.stream(
        "POST", "/agent/stream", json={"session_id": "s2", "message": "会失败"}
    ) as response:
        events = [
            json.loads(line[6:])
            for line in response.iter_lines()
            if line.startswith("data: ")
        ]

    assert events[-1]["event"] == "error"
    assert "模型服务不可用" in events[-1]["detail"]
    assert api.get("/sessions/s2/messages").status_code == 404


def test_agent_health_reports_configuration(api, search_key):
    data = api.get("/agent/health").json()

    assert data["status"] == "ok"
    assert data["api_key_configured"] is True
    assert data["search_enabled"] is True
    assert data["tools"] == ["search_web", "calculate", "search_notes", "generate_document"]
    assert data["knowledge_docs"] > 0
    assert data["llm_timeout"] > 0


def test_agent_health_hides_search_without_key(api):
    data = api.get("/agent/health").json()

    assert data["search_enabled"] is False
    assert data["tools"] == ["calculate", "search_notes", "generate_document"]
