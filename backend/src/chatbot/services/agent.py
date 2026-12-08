"""Agent 循环：让模型自主决定是否调用搜索工具。

一轮 Agent 的流程：

1. 把 system 提示词 + 会话历史 + 本轮问题发给模型，并附上 ``search_web`` 工具定义；
2. 模型返回 ``tool_calls`` 时执行搜索，把结果以 ``role=tool`` 消息追加回对话；
3. 再次请求模型，直到模型不再调用工具，得到最终回答；
4. 轮数超过上限时，强制模型「基于已有结果直接回答」，避免死循环。

工具执行失败不会向上抛异常，而是把错误作为工具结果回传给模型，
由模型决定如何向用户解释，接口层因此不会返回 500。
"""

import json
from dataclasses import dataclass, field
from typing import Any

from openai import OpenAI

from chatbot.core.config import Settings
from chatbot.services.search import search_web

# 工具定义：模型通过这些描述判断什么时候该联网搜索
SEARCH_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": "当需要最新信息、事实核查或用户明确要求联网搜索时，搜索互联网。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "count": {"type": "integer", "description": "返回结果数量，默认 3"},
            },
            "required": ["query"],
        },
    },
}

# 超过最大轮数后追加的收口指令
FORCE_ANSWER_PROMPT = "请基于已有搜索结果直接回答，不要再调用工具。"


class AgentError(RuntimeError):
    """Agent 无法给出可用回答时抛出，由接口层转换为 502。"""


@dataclass
class AgentResult:
    """一次 Agent 调用的结果：最终回答、执行步骤与来源。"""

    reply: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)


def _assistant_message(message: Any) -> dict[str, Any]:
    """把 SDK 返回的 assistant 消息转成可再次发送的普通字典。"""
    tool_calls = [
        {
            "id": call.id,
            "type": "function",
            "function": {
                "name": call.function.name,
                "arguments": call.function.arguments,
            },
        }
        for call in message.tool_calls
    ]
    return {
        "role": "assistant",
        "content": message.content or None,
        "tool_calls": tool_calls,
    }


def _parse_arguments(raw: str | None) -> dict[str, Any]:
    """解析工具参数；模型偶尔会给出非法 JSON，此时按空参数处理。"""
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _run_tool(name: str, arguments: dict[str, Any], search) -> list[dict[str, str]]:
    """执行一次工具调用；未知工具与执行异常都转成错误结果。"""
    if name != "search_web":
        return [{"error": f"未知工具：{name}"}]

    query = str(arguments.get("query") or "").strip()
    if not query:
        return [{"error": "搜索关键词为空"}]

    try:
        count = max(1, min(int(arguments.get("count", 3)), 5))
    except (TypeError, ValueError):
        count = 3

    try:
        return search(query, count)
    except Exception as exc:  # 搜索实现可能来自第三方，任何异常都要降级
        return [{"error": f"{type(exc).__name__}: {exc}"}]


def run_agent(
    client: OpenAI,
    messages: list[dict[str, Any]],
    settings: Settings,
    search=None,
) -> AgentResult:
    """执行 Agent 循环并返回最终回答、步骤与来源。

    参数:
        client: OpenAI 兼容客户端，测试中可替换为假实现。
        messages: 已包含 system 提示词、历史与本轮用户消息的列表。
        settings: 模型名、温度、最大轮数等配置。
        search: 搜索函数，默认使用 :func:`chatbot.services.search.search_web`。
    """
    search_fn = search or search_web
    conversation: list[dict[str, Any]] = list(messages)
    steps: list[dict[str, Any]] = []
    sources: dict[str, dict[str, str]] = {}

    for _ in range(settings.agent_max_steps):
        response = client.chat.completions.create(
            model=settings.model,
            temperature=settings.temperature,
            messages=conversation,
            tools=[SEARCH_TOOL],
            tool_choice="auto",
        )
        message = response.choices[0].message
        tool_calls = getattr(message, "tool_calls", None) or []

        if not tool_calls:
            reply = (message.content or "").strip()
            if not reply:
                raise AgentError("模型返回了空回复")
            return AgentResult(reply, steps, list(sources.values()))

        conversation.append(_assistant_message(message))

        for call in tool_calls:
            arguments = _parse_arguments(call.function.arguments)
            results = _run_tool(call.function.name, arguments, search_fn)

            valid = [item for item in results if item.get("url")]
            if call.function.name == "search_web":
                steps.append(
                    {
                        "type": "search",
                        "query": str(arguments.get("query") or ""),
                        "count": len(valid),
                    }
                )
            # 同一 URL 只保留一次，来源按出现顺序排列
            for item in valid:
                url = item["url"]
                if url not in sources:
                    sources[url] = {"title": item.get("title", ""), "url": url}

            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(results, ensure_ascii=False),
                }
            )

    # 轮数用尽：强制收口，且不再提供工具
    conversation.append({"role": "user", "content": FORCE_ANSWER_PROMPT})
    final = client.chat.completions.create(
        model=settings.model,
        temperature=settings.temperature,
        messages=conversation,
    )
    reply = (final.choices[0].message.content or "").strip()
    if not reply:
        raise AgentError("模型返回了空回复")
    return AgentResult(reply, steps, list(sources.values()))
