"""联网搜索工具。

Agent 的 ``search_web`` 工具实现：调用搜索服务并把结果裁剪成统一结构。
约定 ``search_web(query, count) -> list[dict]`` 的签名固定，
更换 Tavily / Bing / Serper 等供应商时只改本文件，Agent 循环不用动。

默认接智谱 Web Search（与模型共用同一个 Key，请求体用 ``search_query``），
同时兼容 DeepSeek ``/v1/tools/search`` 风格的 ``results`` 响应。
失败时不抛异常，而是返回 ``[{"error": "..."}]``，
让模型看到错误后降级回答，接口不会因此返回 500。
"""

from typing import Any

import httpx

from chatbot.core.config import Settings, get_settings

# 每条摘要的最大长度，避免把过长内容塞进上下文
MAX_SUMMARY_CHARS = 500

# 智谱 Web Search 的域名特征，用来决定请求体与响应解析方式
ZHIPU_HOST = "bigmodel.cn"


def search_configured(settings: Settings) -> bool:
    """是否配置了可用的搜索密钥；空字符串同样视为未配置。"""
    key = settings.search_api_key
    return bool(key and key.get_secret_value().strip())


def _normalize(item: dict[str, Any]) -> dict[str, str]:
    """把不同搜索服务的字段统一成 title / url / summary。"""
    url = str(item.get("url") or item.get("link") or "").strip()
    title = str(item.get("title") or item.get("name") or url).strip()
    summary = str(item.get("summary") or item.get("content") or item.get("snippet") or "").strip()
    return {"title": title, "url": url, "summary": summary[:MAX_SUMMARY_CHARS]}


def _request_body(settings: Settings, query: str, count: int) -> dict[str, Any]:
    """按供应商拼请求体：智谱用 search_query/search_engine，其余用 query/count。"""
    if ZHIPU_HOST in settings.search_url:
        return {
            "search_engine": settings.search_engine,
            "search_query": query,
            "count": count,
        }
    return {"query": query, "count": count, "need_content": False}


def _extract_items(payload: Any) -> list[dict[str, Any]]:
    """兼容智谱的 search_result 与 DeepSeek 的 results 两种字段名。"""
    if not isinstance(payload, dict):
        return []
    for key in ("search_result", "results"):
        items = payload.get(key)
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    return []


def search_web(query: str, count: int = 3) -> list[dict[str, str]]:
    """执行一次联网搜索。

    参数:
        query: 搜索关键词。
        count: 期望返回的结果条数，服务端可能返回更少。

    返回:
        ``[{"title", "url", "summary"}]``；失败时返回 ``[{"error": "..."}]``。
    """
    settings = get_settings()
    if not search_configured(settings):
        return [{"error": "未配置 CHATBOT_SEARCH_API_KEY，无法联网搜索"}]

    try:
        response = httpx.post(
            settings.search_url,
            headers={
                "Authorization": f"Bearer {settings.search_api_key.get_secret_value()}",
                "Content-Type": "application/json",
            },
            json=_request_body(settings, query, count),
            timeout=settings.search_timeout,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return [{"error": f"{type(exc).__name__}: {exc}"}]

    items = _extract_items(payload)
    if not items:
        return [{"error": "搜索服务返回格式不正确或没有结果"}]

    results = [_normalize(item) for item in items]
    return [item for item in results if item["url"]][:count] or [{"error": "搜索无结果"}]

