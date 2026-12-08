"""联网搜索工具。

Agent 的 ``search_web`` 工具实现：调用搜索服务并把结果裁剪成统一结构。
约定 ``search_web(query, count) -> list[dict]`` 的签名固定，
更换 Tavily / Bing / Serper 等供应商时只改本文件，Agent 循环不用动。

失败时不抛异常，而是返回 ``[{"error": "..."}]``，
让模型看到错误后降级回答，接口不会因此返回 500。
"""

from typing import Any

import httpx

from chatbot.core.config import get_settings

# 每条摘要的最大长度，避免把过长内容塞进上下文
MAX_SUMMARY_CHARS = 500


def _normalize(item: dict[str, Any]) -> dict[str, str]:
    """把不同搜索服务的字段统一成 title / url / summary。"""
    url = str(item.get("url") or item.get("link") or "").strip()
    title = str(item.get("title") or item.get("name") or url).strip()
    summary = str(item.get("summary") or item.get("content") or item.get("snippet") or "").strip()
    return {"title": title, "url": url, "summary": summary[:MAX_SUMMARY_CHARS]}


def search_web(query: str, count: int = 3) -> list[dict[str, str]]:
    """执行一次联网搜索。

    参数:
        query: 搜索关键词。
        count: 期望返回的结果条数，服务端可能返回更少。

    返回:
        ``[{"title", "url", "summary"}]``；失败时返回 ``[{"error": "..."}]``。
    """
    settings = get_settings()
    if settings.search_api_key is None:
        return [{"error": "未配置 CHATBOT_SEARCH_API_KEY，无法联网搜索"}]

    try:
        response = httpx.post(
            settings.search_url,
            headers={
                "Authorization": f"Bearer {settings.search_api_key.get_secret_value()}",
                "Content-Type": "application/json",
            },
            json={"query": query, "count": count, "need_content": False},
            timeout=settings.search_timeout,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return [{"error": f"{type(exc).__name__}: {exc}"}]

    items = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return [{"error": "搜索服务返回格式不正确"}]

    results = [_normalize(item) for item in items if isinstance(item, dict)]
    return [item for item in results if item["url"]][:count] or [{"error": "搜索无结果"}]
