"""Agent 循环离线单元测试：工具调用、失败降级、最大轮数与空回复。"""

import json
from types import SimpleNamespace

import pytest

from chatbot.core.config import Settings
from chatbot.services.agent import AgentError, iter_agent, run_agent


def tool_call_message(query: str = "DeepSeek 新模型", calls=1):
    """构造一条带 tool_calls 的 assistant 消息。"""
    tool_calls = [
        SimpleNamespace(
            id=f"call_{index}",
            function=SimpleNamespace(
                name="search_web",
                arguments=f'{{"query": "{query}", "count": 2}}',
            ),
        )
        for index in range(calls)
    ]
    return SimpleNamespace(content=None, tool_calls=tool_calls)


def answer_message(text: str):
    """构造一条普通的最终回答消息（没有工具调用）。"""
    return SimpleNamespace(content=text, tool_calls=None)


def named_tool_call(name: str, arguments: dict):
    """构造指定工具与参数的 tool_calls 消息。"""
    return SimpleNamespace(
        content=None,
        tool_calls=[
            SimpleNamespace(
                id="call_custom",
                function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
            )
        ],
    )


class ScriptedClient:
    """按脚本依次返回消息，并记录每次请求参数。"""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        message = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def settings() -> Settings:
    return Settings(api_key="test", agent_max_steps=3)


def test_tool_call_then_final_answer(settings):
    client = ScriptedClient([tool_call_message(), answer_message("根据搜索结果，……")])
    searched: list[tuple[str, int]] = []

    def fake_search(query: str, count: int = 3):
        searched.append((query, count))
        return [
            {"title": "A", "url": "https://a.example", "summary": "a"},
            {"title": "A 重复", "url": "https://a.example", "summary": "a2"},
            {"title": "B", "url": "https://b.example", "summary": "b"},
        ]

    result = run_agent(
        client,
        [{"role": "user", "content": "最近有什么新模型"}],
        settings,
        fake_search,
    )

    assert result.reply == "根据搜索结果，……"
    assert searched == [("DeepSeek 新模型", 2)]
    assert len(result.steps) == 1
    step = result.steps[0]
    assert (step["type"], step["tool"], step["query"], step["count"]) == (
        "search",
        "search_web",
        "DeepSeek 新模型",
        3,
    )
    assert step["status"] == "ok"
    # 同一 URL 只保留一条来源
    assert [item["url"] for item in result.sources] == [
        "https://a.example",
        "https://b.example",
    ]
    # 第二次请求里必须带上 tool 角色结果
    tool_messages = [item for item in client.calls[1]["messages"] if item["role"] == "tool"]
    assert tool_messages and "a.example" in tool_messages[0]["content"]


def test_search_failure_degrades_to_direct_answer(settings):
    client = ScriptedClient([tool_call_message(), answer_message("搜索不可用，我先直接回答")])

    def broken_search(query: str, count: int = 3):
        raise RuntimeError("搜索服务不可用")

    result = run_agent(client, [{"role": "user", "content": "问题"}], settings, broken_search)

    assert result.reply == "搜索不可用，我先直接回答"
    assert len(result.steps) == 1
    assert result.steps[0]["type"] == "search"
    assert result.steps[0]["count"] == 0
    assert result.steps[0]["status"] == "error"
    assert result.sources == []
    # 错误信息应该作为工具结果回传，而不是抛给接口层
    tool_messages = [item for item in client.calls[1]["messages"] if item["role"] == "tool"]
    assert "搜索服务不可用" in tool_messages[0]["content"]


def test_max_steps_forces_final_answer(settings):
    always_tool = tool_call_message()
    client = ScriptedClient([always_tool, always_tool, always_tool, answer_message("收口回答")])

    result = run_agent(client, [{"role": "user", "content": "循环"}], settings, lambda *_args: [])

    # 3 轮工具循环 + 1 次强制收口
    assert len(client.calls) == settings.agent_max_steps + 1
    assert "tools" not in client.calls[-1]
    assert result.reply == "收口回答"


def test_unknown_tool_returns_error_result(settings):
    call = SimpleNamespace(
        id="call_x",
        function=SimpleNamespace(name="run_code", arguments="{}"),
    )
    client = ScriptedClient(
        [SimpleNamespace(content=None, tool_calls=[call]), answer_message("无法使用该工具")]
    )

    result = run_agent(client, [{"role": "user", "content": "试试"}], settings, lambda *_args: [])

    assert len(result.steps) == 1
    assert result.steps[0]["type"] == "unknown"
    assert result.steps[0]["status"] == "error"
    tool_messages = [item for item in client.calls[1]["messages"] if item["role"] == "tool"]
    assert "未知工具" in tool_messages[0]["content"]


def test_empty_reply_raises_agent_error(settings):
    client = ScriptedClient([answer_message("   ")])

    with pytest.raises(AgentError):
        run_agent(client, [{"role": "user", "content": "空回复"}], settings, lambda *_args: [])


def test_calculator_tool_returns_exact_result(settings):
    client = ScriptedClient(
        [named_tool_call("calculate", {"expression": "(12+8)*3"}), answer_message("结果是 60")]
    )

    result = run_agent(client, [{"role": "user", "content": "算一下"}], settings)

    assert result.reply == "结果是 60"
    assert result.steps[0]["type"] == "calculator"
    assert result.steps[0]["status"] == "ok"
    assert "60" in result.steps[0]["detail"]
    assert result.sources == []
    tool_messages = [item for item in client.calls[1]["messages"] if item["role"] == "tool"]
    assert "60" in tool_messages[0]["content"]


def test_notes_tool_returns_project_citation(settings):
    client = ScriptedClient(
        [named_tool_call("search_notes", {"query": "Agent 最多几轮"}), answer_message("最多 5 轮")]
    )

    result = run_agent(client, [{"role": "user", "content": "项目里 Agent 最多几轮"}], settings)

    assert result.reply == "最多 5 轮"
    assert result.steps[0]["type"] == "notes"
    assert result.steps[0]["count"] >= 1
    assert result.sources[0]["url"].startswith("notes://")


def test_iter_agent_emits_step_events_and_trace(settings):
    client = ScriptedClient([tool_call_message(), answer_message("完成")])
    events = list(
        iter_agent(
            client,
            [{"role": "user", "content": "问题"}],
            settings,
            lambda query, count=3: [{"title": "A", "url": "https://a.example", "summary": "a"}],
        )
    )

    assert [event["event"] for event in events] == ["step_start", "step_end", "done"]
    assert events[0]["step"]["status"] == "running"
    assert events[1]["step"]["status"] == "ok"
    assert events[2]["trace_id"]
    assert events[2]["duration_ms"] >= 0
