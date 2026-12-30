"""FastAPI 服务入口：普通对话、流式对话、会话管理与学习功能。"""

import json
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from chatbot.core.config import Settings, get_settings
from chatbot.models.schemas import (
    AgentHealth,
    AgentResponse,
    ChatRequest,
    ChatResponse,
    SessionList,
    SessionMessages,
    StudyWordRequest,
    StudyWordResponse,
)
from chatbot.repositories.session_store import SessionStore
from chatbot.services.agent import AgentError, build_tools, iter_agent, run_agent
from chatbot.services.llm import (
    ModelCallError,
    chat_reply,
    create_client,
    stream_reply,
    word_explain_messages,
)
from chatbot.services.notes import KNOWLEDGE_DIR
from chatbot.services.search import search_configured

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
# Vue 构建产物目录：backend/src/chatbot/api -> 仓库根 -> frontend/dist
DIST_DIR = Path(__file__).resolve().parents[4] / "frontend" / "dist"
DIST_INDEX = DIST_DIR / "index.html"

app = FastAPI(
    title="智能式AI对话机器人",
    version="0.4.0",
    # 关掉默认的 CDN 版文档页，改用仓库内自带的 Swagger 资源：
    # 答辩现场即使没有外网，/docs 也能正常打开和调试
    docs_url=None,
    redoc_url=None,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _files_dir() -> Path:
    """生成文件目录：与 documents/agent 使用同一份配置，保证写入与下载是同一目录。

    导入阶段不能强依赖完整配置（缺 CHATBOT_API_KEY 时也要能启动并提示 503），
    因此校验失败时退回默认值。
    """
    try:
        return Path(get_settings().files_dir)
    except ValidationError:
        return Path("files")


# Agent 生成的 Word / PPT 落盘目录，通过 /files/<文件名> 直接下载
FILES_DIR = _files_dir()
FILES_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/files", StaticFiles(directory=FILES_DIR), name="files")
# dist 可能尚未构建（例如刚克隆仓库），存在时才挂载静态资源，避免启动报错
if (DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

SettingsDep = Annotated[Settings, Depends(get_settings)]

# 分享到公网时使用的口令 cookie 名
ACCESS_COOKIE = "chatbot_access"

GATE_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>需要访问口令</title>
<style>
 body{{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
      background:#0f172a;color:#e2e8f0;margin:0;
      display:flex;min-height:100vh;align-items:center;justify-content:center}}
 form{{background:#1e293b;padding:28px 24px;border-radius:14px;width:min(88vw,340px)}}
 h1{{font-size:17px;margin:0 0 6px}}
 p{{color:#94a3b8;font-size:13px;margin:0 0 18px;line-height:1.6}}
 input{{width:100%;box-sizing:border-box;padding:11px 12px;border-radius:9px;
       border:1px solid #334155;background:#0f172a;color:#e2e8f0;font-size:15px}}
 button{{width:100%;margin-top:14px;padding:11px;border:0;border-radius:9px;
        background:#2563eb;color:#fff;font-size:15px;font-weight:600}}
</style></head>
<body><form method="get" action="{path}">
<h1>请输入访问口令</h1>
<p>这是私人分享的 AI 聊天助手，输入口令后即可使用。</p>
<input name="k" autocomplete="off" autofocus>
<button type="submit">进入</button>
</form></body></html>"""


def _access_token() -> str:
    """读取配置中的访问口令；未配置时返回空串，表示不设门槛。"""
    token = get_settings().access_token
    return token.get_secret_value().strip() if token else ""


@app.middleware("http")
async def access_gate(request: Request, call_next):
    """公网分享时的访问口令校验。

    未配置 ``CHATBOT_ACCESS_TOKEN`` 时完全放行（本地演示不受影响）；
    配置后：带 ``?k=口令`` 的请求会写 cookie 并重定向到干净地址，
    其余请求返回口令输入页，避免临时公网链接被陌生人使用、消耗模型额度。
    """
    token = _access_token()
    if not token or request.cookies.get(ACCESS_COOKIE) == token:
        return await call_next(request)

    if request.query_params.get("k") == token:
        target = request.url.path or "/"
        response = RedirectResponse(url=target, status_code=302)
        response.set_cookie(
            ACCESS_COOKIE, token, max_age=30 * 24 * 3600, httponly=True, samesite="lax"
        )
        return response

    return HTMLResponse(GATE_HTML.format(path=request.url.path), status_code=401)


def _spa_index() -> Path:
    """优先使用 Vue 构建产物，未构建时回退到旧版静态首页。"""
    return DIST_INDEX if DIST_INDEX.is_file() else STATIC_DIR / "index.html"


def _wants_html(request: Request) -> bool:
    """浏览器直接访问时 Accept 带 text/html；前端 fetch 默认只接受 JSON。"""
    return "text/html" in request.headers.get("accept", "")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """网页版聊天界面：生产态由这里托管 Vue 构建产物。"""
    return FileResponse(_spa_index())


@app.get("/docs", include_in_schema=False)
def api_docs() -> FileResponse:
    """接口文档页。

    Swagger UI 的 JS/CSS 放在 `static/swagger/` 随仓库托管，不依赖外部 CDN，
    断网或校园网环境也能打开；接口定义仍由 FastAPI 自动生成在 `/openapi.json`。
    """
    return FileResponse(STATIC_DIR / "swagger" / "index.html")


@app.get("/docs/", include_in_schema=False)
def api_docs_slash() -> RedirectResponse:
    """带斜杠的地址同样可用，避免被前端兜底路由当成页面请求。"""
    return RedirectResponse(url="/docs")


@lru_cache(maxsize=4)
def _client_for(base_url: str, api_key: str, timeout: float) -> OpenAI:
    """同一个模型服务复用同一个客户端，避免每轮对话都重新建立连接。"""
    return create_client(base_url, api_key, timeout)


def get_client(settings: SettingsDep) -> OpenAI:
    """按配置创建模型客户端，测试中通过 dependency_overrides 替换为假客户端。

    客户端按（base_url, api_key, 超时）缓存：复用底层连接池，避免每条消息都重新 TLS 握手，
    这是回复变慢的主要开销之一。
    """
    try:
        return _client_for(
            settings.base_url,
            settings.api_key.get_secret_value(),
            settings.llm_timeout,
        )
    except ValidationError as exc:  # 缺少 CHATBOT_API_KEY 等必填配置
        raise HTTPException(
            status_code=503, detail="服务未配置模型密钥，请参考 .env.example 设置 CHATBOT_API_KEY。"
        ) from exc


ClientDep = Annotated[OpenAI, Depends(get_client)]


@lru_cache(maxsize=8)
def _store_for(db_path: str) -> SessionStore:
    """同一数据库路径复用同一个 store，避免每次请求重复建表。"""
    return SessionStore(db_path)


def get_store(settings: SettingsDep) -> SessionStore:
    """从配置解析数据库路径；测试通过 dependency_overrides 注入临时数据库。"""
    return _store_for(settings.db_path)


StoreDep = Annotated[SessionStore, Depends(get_store)]


def build_messages(
    settings: Settings, history: list[dict[str, str]], user_text: str
) -> list[dict[str, str]]:
    """拼装本轮请求：system 提示词 + 截断后的历史 + 当前用户消息。

    ``max_history_messages`` 把 system 与本轮用户消息也算在内，因此历史最多
    取 N-2 条，保证最终列表不超过配置上限。
    """
    keep = max(0, settings.max_history_messages - 2)
    recent = history[-keep:] if keep else []
    return [
        {"role": "system", "content": settings.system_prompt},
        *recent,
        {"role": "user", "content": user_text},
    ]


@app.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    settings: SettingsDep,
    client: ClientDep,
    store: StoreDep,
) -> ChatResponse:
    """普通对话接口：同一 session_id 自动延续历史，不同会话互不影响。"""
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="message 不能为空")

    history = store.get_messages(payload.session_id)
    messages = build_messages(settings, history, text)
    try:
        reply = chat_reply(client, messages, settings)
    except (OpenAIError, ModelCallError) as exc:
        raise HTTPException(status_code=502, detail=f"模型调用失败：{exc}") from exc

    store.append(payload.session_id, "user", text)
    store.append(payload.session_id, "assistant", reply)
    store.trim(payload.session_id, settings.max_history_messages)
    return ChatResponse(session_id=payload.session_id, reply=reply)


@app.post("/chat/stream")
def chat_stream(
    payload: ChatRequest,
    settings: SettingsDep,
    client: ClientDep,
    store: StoreDep,
) -> StreamingResponse:
    """流式对话接口：边生成边返回，结束后把完整回复写入会话历史。"""
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="message 不能为空")

    history = store.get_messages(payload.session_id)
    messages = build_messages(settings, history, text)

    def generate() -> Iterator[str]:
        answer: list[str] = []
        buffer: list[str] = []
        buffered = 0
        try:
            for piece in stream_reply(client, messages, settings):
                answer.append(piece)
                buffer.append(piece)
                buffered += len(piece)
                # 攒够一批再下发：减少网络写次数，也减少浏览器重绘次数
                if buffered >= 20 or "\n" in piece:
                    yield "".join(buffer)
                    buffer.clear()
                    buffered = 0
        except (OpenAIError, ModelCallError) as exc:  # 已开始输出，无法再改状态码，直接把错误写进流
            yield f"\n[请求失败] {exc}"
            return

        if buffer:
            yield "".join(buffer)

        # 流式输出结束后一次性落库，保证历史与页面显示一致
        store.append(payload.session_id, "user", text)
        store.append(payload.session_id, "assistant", "".join(answer))
        store.trim(payload.session_id, settings.max_history_messages)

    return StreamingResponse(generate(), media_type="text/plain; charset=utf-8")


@app.post("/agent", response_model=AgentResponse)
def agent(
    payload: ChatRequest,
    settings: SettingsDep,
    client: ClientDep,
    store: StoreDep,
) -> AgentResponse:
    """Agent 对话：模型可自主调用搜索工具，返回回复、步骤与来源。

    与 /chat 共用会话历史；只有整轮成功后才把问答写入数据库，
    避免模型或搜索失败时留下半轮记录。
    """
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="message 不能为空")

    history = store.get_messages(payload.session_id)
    messages = build_messages(settings, history, text)
    try:
        result = run_agent(client, messages, settings)
    except (OpenAIError, ModelCallError) as exc:
        raise HTTPException(status_code=502, detail=f"模型调用失败：{exc}") from exc
    except AgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    store.append(payload.session_id, "user", text)
    store.append(payload.session_id, "assistant", result.reply)
    store.trim(payload.session_id, settings.max_history_messages)
    return AgentResponse(
        session_id=payload.session_id,
        reply=result.reply,
        steps=result.steps,
        sources=result.sources,
        trace_id=result.trace_id,
        duration_ms=result.duration_ms,
    )


@app.post("/agent/stream")
def agent_stream(
    payload: ChatRequest,
    settings: SettingsDep,
    client: ClientDep,
    store: StoreDep,
) -> StreamingResponse:
    """Agent 流式轨迹：用 SSE 推送步骤开始、步骤结束、回答增量与最终结果。

    事件顺序固定为 ``step_start`` → ``step_end``（可能多组）→ 若干 ``answer_delta``
    → ``done``；``answer_delta.delta`` 是逐段到达的文本，前端直接追加，
    ``done.reply`` 是完整回答，用于校正最终文本。
    只有收到 done 事件后才写入历史；客户端中途断开时不会留下半轮记录。
    """
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="message 不能为空")

    history = store.get_messages(payload.session_id)
    messages = build_messages(settings, history, text)

    def generate() -> Iterator[str]:
        try:
            for event in iter_agent(client, messages, settings):
                if event.get("event") == "done":
                    store.append(payload.session_id, "user", text)
                    store.append(payload.session_id, "assistant", event["reply"])
                    store.trim(payload.session_id, settings.max_history_messages)
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except (OpenAIError, ModelCallError, AgentError) as exc:
            error_event = {"event": "error", "detail": str(exc)}
            yield f"data: {json.dumps(error_event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/agent/health", response_model=AgentHealth)
def agent_health(settings: SettingsDep, store: StoreDep) -> AgentHealth:
    """Agent 自检接口：返回模型、密钥、工具与知识库状态，不发起真实模型请求。

    答辩演示前先访问一次，就能确认「密钥有没有配、搜索工具在不在、
    备用模型有没有生效、知识库读到了几篇文档」，避免现场才发现配置缺失。
    """
    return AgentHealth(
        status="ok",
        model=settings.model,
        fallback_model=(settings.fallback_model or "").strip(),
        api_key_configured=bool(settings.api_key.get_secret_value().strip()),
        search_enabled=search_configured(settings),
        tools=[item["function"]["name"] for item in build_tools(settings)],
        agent_max_steps=settings.agent_max_steps,
        llm_timeout=settings.llm_timeout,
        knowledge_docs=len(list(KNOWLEDGE_DIR.glob("*.md"))) if KNOWLEDGE_DIR.is_dir() else 0,
        sessions=len(store.list_session_ids()),
    )


@app.post("/study/word", response_model=StudyWordResponse)
def study_word(
    payload: StudyWordRequest,
    settings: SettingsDep,
    client: ClientDep,
) -> StudyWordResponse:
    """学习功能：讲解指定英文单词并给出例句。"""
    word = payload.word.strip()
    if not word:
        raise HTTPException(status_code=400, detail="word 不能为空")

    try:
        explanation = chat_reply(client, word_explain_messages(word), settings)
    except (OpenAIError, ModelCallError) as exc:
        raise HTTPException(status_code=502, detail=f"模型调用失败：{exc}") from exc

    return StudyWordResponse(word=word, explanation=explanation)


@app.get("/sessions", response_model=SessionList)
def list_sessions(request: Request, store: StoreDep) -> SessionList | FileResponse:
    """会话 ID 列表。

    浏览器地址栏直接访问 /sessions 时返回 Vue 页面（刷新不 404），
    前端 fetch 调用时返回 JSON，两种用途共用同一个路径。
    """
    if _wants_html(request):
        return FileResponse(_spa_index())
    return SessionList(sessions=store.list_session_ids())


@app.get("/sessions/{session_id}/messages", response_model=SessionMessages)
def get_session_messages(
    session_id: str,
    store: StoreDep,
    keyword: str = Query(default="", max_length=100),
) -> SessionMessages:
    """按对话顺序返回指定会话的消息记录；keyword 只过滤包含该词的消息。"""
    if not store.exists(session_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    key = keyword.strip()
    return SessionMessages(
        session_id=session_id,
        messages=store.get_messages(session_id, keyword=key or None),
    )


@app.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: str, store: StoreDep) -> None:
    """清空指定会话；会话不存在时返回 404。"""
    if not store.clear(session_id):
        raise HTTPException(status_code=404, detail="会话不存在")


# 兜底路由必须放在所有 API 路由之后：/chat/u1 这类前端路由刷新时返回 index.html，
# 由 Vue Router 接管，而不是 404。
@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str) -> FileResponse:
    if not DIST_INDEX.is_file():
        raise HTTPException(status_code=404, detail="页面不存在")
    if full_path:
        target = (DIST_DIR / full_path).resolve()
        if target.is_file() and DIST_DIR.resolve() in target.parents:
            return FileResponse(target)
    return FileResponse(DIST_INDEX)
