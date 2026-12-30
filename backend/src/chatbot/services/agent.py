"""Agent 循环：多工具调用、实时步骤事件与来源统计。

一轮 Agent 的流程：

1. 把 system 提示词 + 会话历史 + 本轮问题发给模型，并附上工具定义；
2. 模型返回 ``tool_calls`` 时执行对应工具，把结果以 ``role=tool`` 消息追加回对话；
3. 再次请求模型，直到模型不再调用工具，得到最终回答；
4. 轮数超过上限时，强制模型「基于已有结果直接回答」，避免死循环。

工具执行失败不会向上抛异常，而是把错误作为工具结果回传给模型，
由模型决定如何向用户解释，接口层因此不会返回 500。

工具清单随配置动态生成：没有配置搜索密钥时不向模型暴露 ``search_web``，
避免模型调用一个注定失败的工具。

``iter_agent`` 以事件流的形式产出 ``step_start`` / ``step_end`` / ``answer_delta`` / ``done``，
其中 ``answer_delta`` 是逐字到达的最终回答，``done`` 汇总完整答复、步骤与来源；
``run_agent`` 是它的同步包装，直接消费事件得到聚合结果。
"""

import json
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from openai import OpenAI

from chatbot.core.config import Settings, get_settings
from chatbot.services.calculator import calculate
from chatbot.services.documents import export_document
from chatbot.services.llm import complete, stream_reply
from chatbot.services.notes import search_notes
from chatbot.services.search import search_configured, search_web

# 工具定义：模型通过这些描述判断什么时候该用哪个工具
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

CALCULATOR_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "calculate",
        "description": "计算数学表达式，支持 + - * / // % ** 和括号；需要精确算术时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "例如 (12+8)*3/2"},
            },
            "required": ["expression"],
        },
    },
}

NOTES_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "search_notes",
        "description": "查询本项目的设计、运行方式、接口与 Agent 说明；回答项目问题优先使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要在项目知识库中查找的内容"},
            },
            "required": ["query"],
        },
    },
}

DOCUMENT_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "generate_document",
        "description": (
            "把内容生成为可下载的 Word 文档或 PPT 演示文稿。"
            "用户要求写报告、总结、方案、作业、文档或做 PPT/幻灯片时使用。"
            "content 用 Markdown：以 # 开头写小节标题，以 - 开头写要点，其余为段落。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "enum": ["docx", "pptx"],
                    "description": "docx 生成 Word，pptx 生成 PPT",
                },
                "title": {"type": "string", "description": "文档标题或 PPT 封面标题"},
                "content": {
                    "type": "string",
                    "description": "正文，Markdown 结构：# 小节标题，- 要点，普通行作为段落",
                },
            },
            "required": ["format", "title", "content"],
        },
    },
}


def build_tools(settings: Settings) -> list[dict[str, Any]]:
    """按当前配置生成工具清单。

    没有搜索密钥时不向模型暴露 ``search_web``：模型看不到的工具不会去调用，
    既少一轮无效请求，也不会因为工具必然失败而给出「搜索不到」的回答。
    """
    tools = [CALCULATOR_TOOL, NOTES_TOOL, DOCUMENT_TOOL]
    if search_configured(settings):
        tools.insert(0, SEARCH_TOOL)
    return tools

# 超过最大轮数后追加的收口指令
FORCE_ANSWER_PROMPT = "请基于已有结果直接回答，不要再调用工具。"


class AgentError(RuntimeError):
    """Agent 无法给出可用回答时抛出，由接口层转换为 502。"""


@dataclass
class AgentResult:
    """一次 Agent 调用的结果：最终回答、步骤、来源与轨迹信息。"""

    reply: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)
    trace_id: str = ""
    duration_ms: int = 0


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


def _tool_type(name: str) -> str:
    return {
        "search_web": "search",
        "calculate": "calculator",
        "search_notes": "notes",
        "generate_document": "document",
    }.get(name, "unknown")


# 代码里真实实现的工具；模型给出的其它名字一律按「未知工具」处理
KNOWN_TOOL_NAMES = {"search_web", "calculate", "search_notes", "generate_document"}


def _query_of(name: str, arguments: dict[str, Any]) -> str:
    if name == "calculate":
        key = "expression"
    elif name == "generate_document":
        key = "title"
    else:
        key = "query"
    return str(arguments.get(key) or "").strip()


def _execute_tool(
    name: str,
    arguments: dict[str, Any],
    search_fn,
    notes_fn,
    enabled: set[str] | None = None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """执行一次工具调用，返回工具结果与可观测的步骤记录。

    ``enabled`` 为本轮真实暴露给模型的工具名集合；模型偶尔会「凭空」调用
    未启用的工具，这里直接回一条错误结果让模型改口，而不是去发一次注定失败的请求。
    """
    started = time.perf_counter()
    step: dict[str, Any] = {
        "type": _tool_type(name),
        "tool": name,
        "query": _query_of(name, arguments),
        "count": 0,
        "status": "ok",
        "detail": "",
        "duration_ms": 0,
    }

    if name not in KNOWN_TOOL_NAMES:
        results = [{"error": f"未知工具：{name}"}]
        step["status"] = "error"
        step["detail"] = "未知工具"
    elif enabled is not None and name not in enabled:
        results = [{"error": f"工具未启用：{name}"}]
        step["status"] = "error"
        step["detail"] = "工具未启用"
    elif name == "search_web":
        query = step["query"]
        if not query:
            results: list[dict[str, str]] = [{"error": "搜索关键词为空"}]
            step["status"] = "error"
        else:
            try:
                count = max(1, min(int(arguments.get("count", 3)), 5))
            except (TypeError, ValueError):
                count = 3
            try:
                results = search_fn(query, count)
            except Exception as exc:  # 搜索实现可能来自第三方，任何异常都要降级
                results = [{"error": f"{type(exc).__name__}: {exc}"}]
                step["status"] = "error"
        valid = [item for item in results if item.get("url")]
        step["count"] = len(valid)
        step["detail"] = f"{len(valid)} 条结果" if step["status"] == "ok" else "搜索失败"

    elif name == "calculate":
        expression = step["query"]
        results = calculate(expression)
        if results and results[0].get("error"):
            step["status"] = "error"
            step["detail"] = results[0]["error"]
        else:
            step["count"] = 1
            step["detail"] = results[0].get("summary", "") if results else ""

    elif name == "search_notes":
        query = step["query"]
        if not query:
            results = [{"error": "知识库查询为空"}]
            step["status"] = "error"
        else:
            try:
                results = notes_fn(query)
            except Exception as exc:
                results = [{"error": f"{type(exc).__name__}: {exc}"}]
                step["status"] = "error"
        valid = [item for item in results if item.get("url")]
        step["count"] = len(valid)
        step["detail"] = f"{len(valid)} 段命中" if step["status"] == "ok" else "知识库查询失败"

    elif name == "generate_document":
        results = export_document(
            str(arguments.get("format") or "docx"),
            str(arguments.get("title") or ""),
            str(arguments.get("content") or ""),
            get_settings().files_dir,
        )
        if results and results[0].get("error"):
            step["status"] = "error"
            step["detail"] = results[0]["error"]
        else:
            step["count"] = 1
            step["detail"] = results[0].get("summary", "")

    step["duration_ms"] = round((time.perf_counter() - started) * 1000)
    return results, step


def iter_agent(
    client: OpenAI,
    messages: list[dict[str, Any]],
    settings: Settings,
    search=None,
    notes=None,
) -> Iterator[dict[str, Any]]:
    """执行 Agent 循环，按事件流产出步骤开始、步骤结束、回答增量与最终结果。"""
    search_fn = search or search_web
    notes_fn = notes or search_notes
    conversation: list[dict[str, Any]] = list(messages)
    tools = build_tools(settings)
    enabled = {item["function"]["name"] for item in tools}
    steps: list[dict[str, Any]] = []
    sources: dict[str, dict[str, str]] = {}
    trace_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    used_tool = False

    def done(reply: str) -> dict[str, Any]:
        return {
            "event": "done",
            "trace_id": trace_id,
            "reply": reply,
            "steps": steps,
            "sources": list(sources.values()),
            "duration_ms": round((time.perf_counter() - started) * 1000),
        }

    for _ in range(settings.agent_max_steps):
        # 决策轮：非流式请求，模型要么给出最终回答，要么给出工具调用
        response = complete(client, conversation, settings, tools=tools)
        message = response.choices[0].message
        tool_calls = getattr(message, "tool_calls", None) or []

        if not tool_calls:
            reply = (message.content or "").strip()
            if not reply:
                raise AgentError("模型返回了空回复")
            if not used_tool:
                # 没用到工具：这一轮就是最终回答，直接作为增量下发，不必再请求一次
                yield {"event": "answer_delta", "trace_id": trace_id, "delta": reply}
                yield done(reply)
                return
            # 用过工具：丢弃这一轮结果，改用流式请求重新生成，让用户看到逐字输出
            break

        used_tool = True
        conversation.append(_assistant_message(message))

        for call in tool_calls:
            name = call.function.name
            arguments = _parse_arguments(call.function.arguments)
            yield {
                "event": "step_start",
                "trace_id": trace_id,
                "step": {
                    "type": _tool_type(name),
                    "tool": name,
                    "query": _query_of(name, arguments),
                    "status": "running",
                },
            }

            results, step = _execute_tool(name, arguments, search_fn, notes_fn, enabled)
            steps.append(step)
            yield {"event": "step_end", "trace_id": trace_id, "step": step}

            # 同一 URL 只保留一次，来源按出现顺序排列
            for item in results:
                url = str(item.get("url") or "")
                allowed = url.startswith(("http://", "https://", "notes://", "/files/"))
                if allowed and url not in sources:
                    sources[url] = {"title": item.get("title", ""), "url": url}

            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(results, ensure_ascii=False),
                }
            )
    else:
        # 轮数用尽：追加强制收口指令，且最终请求不再提供工具
        conversation.append({"role": "user", "content": FORCE_ANSWER_PROMPT})

    # 最终回答走流式：逐段下发 answer_delta，done 时给出完整文本
    pieces: list[str] = []
    for piece in stream_reply(client, conversation, settings):
        pieces.append(piece)
        yield {"event": "answer_delta", "trace_id": trace_id, "delta": piece}

    reply = "".join(pieces).strip()
    if not reply:
        raise AgentError("模型返回了空回复")
    yield done(reply)


def run_agent(
    client: OpenAI,
    messages: list[dict[str, Any]],
    settings: Settings,
    search=None,
    notes=None,
) -> AgentResult:
    """执行 Agent 循环并返回最终回答、步骤、来源与轨迹信息。"""
    result: dict[str, Any] | None = None
    for event in iter_agent(client, messages, settings, search, notes):
        if event.get("event") == "done":
            result = event

    if result is None:
        raise AgentError("Agent 未返回结果")
    return AgentResult(
        reply=result["reply"],
        steps=result["steps"],
        sources=result["sources"],
        trace_id=result["trace_id"],
        duration_ms=result["duration_ms"],
    )
