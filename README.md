# 智能式AI对话机器人

[![CI](https://github.com/yzbpk/cli-chatbot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/yzbpk/cli-chatbot/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776ab)](https://www.python.org/)
[![Vue](https://img.shields.io/badge/Vue-3.5-42b883)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

用 Python 编写的大模型对话程序：既可以在命令行里聊天，也可以作为 FastAPI 服务提供 HTTP 接口，支持多轮会话、流式输出与 SQLite 会话持久化；前端是 Vue 3 单页应用（Vue Router + Pinia），后端还提供可调用多工具的 Agent 循环与实时轨迹接口。

Agent 模式支持四种工具：联网搜索、安全计算器、项目知识库（轻量 RAG）、文档与 PPT 生成。`/agent/stream` 用 SSE 实时推送每一步的工具、耗时和状态，回答附带去重来源与轨迹 ID，前端可以像看调试器一样看到 Agent 的执行过程。

配置统一由 `pydantic-settings` 管理，所有可变参数均可通过 `.env` 覆盖，代码中不硬编码任何密钥。项目用 `uv` + `pyproject.toml` 统一管理依赖与工具配置。

## 目录结构

```
cli-chatbot/
├── backend/                      # 后端（FastAPI + SQLAlchemy ORM）
│   ├── src/chatbot/
│   │   ├── api/                  # HTTP 路由与 SPA 托管
│   │   ├── core/                 # 配置
│   │   ├── models/               # Pydantic 请求/响应模型
│   │   ├── repositories/         # SQLAlchemy 会话存储
│   │   ├── services/             # 模型调用、Agent 循环、搜索、计算器、知识库
│   │   └── static/               # 旧版单页页面（备用）
│   ├── knowledge/                # 项目知识库（Markdown，供 search_notes 检索）
│   ├── tests/                    # 后端离线测试
│   ├── pyproject.toml            # 后端依赖与工具配置
│   ├── uv.lock                   # 后端依赖锁文件
│   └── .env.example              # 后端环境变量示例
├── frontend/                     # 前端（Vue 3 + Vite + Router + Pinia）
│   ├── src/
│   │   ├── api/                  # fetch / 流式读取封装
│   │   ├── components/           # 会话列表、消息、输入框、Agent 过程
│   │   ├── router/               # 路由表
│   │   ├── stores/               # Pinia 状态
│   │   └── views/                # 聊天页、会话管理页、404
│   ├── package.json
│   └── vite.config.js            # 开发代理 /api → 8000
├── docs/                         # 软件设计说明书、答辩讲稿与项目文档
├── .github/workflows/ci.yml      # CI：ruff + pytest + 前端构建
├── Dockerfile                    # 多阶段构建（前端编译 + 后端运行时）
├── LICENSE                       # MIT
└── README.md                     # 本文件
```

## 配置说明

所有可变参数都定义在 `src/chatbot/core/config.py` 的 `Settings` 里，运行时通过 `CHATBOT_*` 环境变量或 `.env` 覆盖，代码中不硬编码。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CHATBOT_API_KEY` | 无（必填） | 大模型服务 API Key，使用 `SecretStr` 接收，打印配置时自动脱敏 |
| `CHATBOT_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容接口地址 |
| `CHATBOT_MODEL` | `gpt-4o-mini` | 模型名称 |
| `CHATBOT_TEMPERATURE` | `0.7` | 采样温度，超出 0~2 抛 `ValidationError` |
| `CHATBOT_SYSTEM_PROMPT` | 内置项目提示词（说明项目背景与四个工具的调用规则） | 系统提示词，可整体覆盖 |
| `CHATBOT_MAX_HISTORY_MESSAGES` | `20` | 每次请求携带的历史消息条数上限 |
| `CHATBOT_DB_PATH` | `chat.db` | SQLite 数据库文件路径 |
| `CHATBOT_SEARCH_API_KEY` | 无（可选） | 联网搜索 Key；默认搜索服务是智谱 Web Search，可直接填与模型相同的 Key；不填时 Agent 不向模型暴露搜索工具 |
| `CHATBOT_SEARCH_URL` | `https://open.bigmodel.cn/api/paas/v4/web_search` | 搜索接口地址；也兼容 DeepSeek `/v1/tools/search` 的 `results` 响应 |
| `CHATBOT_SEARCH_ENGINE` | `search_std` | 智谱搜索档位：`search_std` / `search_pro` / `search_plus` |
| `CHATBOT_SEARCH_TIMEOUT` | `20` | 单次搜索超时（秒，最小 1） |
| `CHATBOT_AGENT_MAX_STEPS` | `5` | Agent 最多工具调用轮数（1~10） |
| `CHATBOT_LLM_TIMEOUT` | `45` | 单次模型请求超时（秒），超时后进入重试，界面不会无限等待 |
| `CHATBOT_LLM_MAX_RETRIES` | `1` | 超时 / 限流 / 连接失败时的额外重试次数（0~3） |
| `CHATBOT_LLM_RETRY_BACKOFF` | `0.6` | 重试前等待秒数，按第几次重试线性递增 |
| `CHATBOT_FALLBACK_MODEL` | 空 | 备用模型名；主模型重试后仍失败时自动切换，留空表示不降级 |
| `CHATBOT_FILES_DIR` | `files` | Agent 生成的 Word / PPT 落盘目录，由 `/files` 挂载提供下载 |
| `CHATBOT_ACCESS_TOKEN` | 空 | 访问口令；填写后需带 `?k=口令` 才能访问，用于临时公网分享 |

```bash
cd backend
copy .env.example .env   # 复制到 backend/.env，再填入 CHATBOT_API_KEY
```

## 快速开始

### 后端（必须在 `backend/` 目录下执行）

```bash
cd backend
uv sync                                          # 安装全部依赖，创建 .venv
uv run chatbot                                   # 命令行对话
uv run uvicorn chatbot.api.app:app --port 8000   # 起 HTTP 服务
uv run pytest                                    # 运行测试
uv run ruff check .                              # 代码检查
```

### 前端（必须在 `frontend/` 目录下执行）

```bash
cd frontend
npm install                                      # 安装依赖（Vue、Vue Router、Pinia）
npm run dev                                      # 开发服务器 http://localhost:5173
npm run build                                    # 生产构建，产物在 frontend/dist
```

开发态：前端 5173 把 `/api` 代理到 `http://127.0.0.1:8000`，因此需要同时启动后端。

生产态：先 `npm run build`，再启动后端，直接访问 http://127.0.0.1:8000 即可；FastAPI 会托管 `frontend/dist`，刷新 `/chat/u1` 这类前端路由不会 404。

> 仓库里已经带了 `frontend/dist` 构建产物（约 223 KB），所以克隆后**不装 Node 也能直接跑**：`cd backend && uv sync && uv run uvicorn chatbot.api.app:app --port 8000`。改过前端源码后再执行一次 `npm run build` 覆盖即可。

如果后端不在本机 8000 端口，可在 `frontend/.env.local` 里设置 `VITE_API_BASE=http://你的地址:端口`。

### 部署

**本地启动（默认方式）**：先 `npm run build`，再 `uv run uvicorn chatbot.api.app:app --host 127.0.0.1 --port 8000`，访问 http://127.0.0.1:8000 。FastAPI 同时承担三件事：托管 `frontend/dist`、把 `/assets` 与 `/files` 挂成静态目录、用 `/{full_path:path}` 兜底返回 `index.html`，所以刷新 `/chat/u1` 这类前端路由不会 404。

**Docker**：

```bash
docker build -t cli-chatbot .
docker run -p 8000:8000 -e CHATBOT_API_KEY=你的Key -v chatbot-data:/app/data cli-chatbot
```

镜像用两个阶段：`node:20-alpine` 阶段执行 `npm ci && npm run build` 产出 `dist`，`python:3.12-slim` 阶段只装后端依赖并把 `dist` 拷进 `/app/frontend/dist`。数据库与生成的文档落在 `/app/data`（由 `CHATBOT_DB_PATH`、`CHATBOT_FILES_DIR` 指向），挂载卷即可持久化。

**CI**：`.github/workflows/ci.yml` 在每次 push 与 PR 时跑三个 job——后端 `uv sync --frozen` + `ruff check` + `pytest`，前端 `npm ci` + `npm run build`，再执行 `docker build` 并起容器验证首页与 `/agent/health`。测试全部离线（模型客户端被替换为假实现），所以 CI 不需要任何密钥。

#### 前端功能

- `/chat/:sessionId?`：聊天页，会话列表 + 消息区 + 输入框，支持刷新/深链
- `/sessions`：会话管理页，可打开、新建、删除会话
- 普通模式走 `/chat/stream` 流式显示；打开「Agent 模式」走 `/agent/stream`，实时展示搜索 / 计算 / 知识库步骤、每步耗时、来源与 trace_id
- 助手回复按 Markdown 渲染（标题、列表、代码块），并提供一键复制；停止生成时给出中性提示
- Agent 轨迹支持一键复制为 JSON，方便调试与答辩演示
- 状态集中在 Pinia（`src/stores/chat.js`），组件只负责展示与触发事件

命令行对话示例：

```
$ uv run chatbot
你：你好
助手：你好！有什么可以帮你的？
你：exit
再见。
```

回复边生成边打印（模型用 `stream=True`），结束后只补一个换行，不会出现空行堆积。

## HTTP 服务（FastAPI）

```bash
uv run uvicorn chatbot.api.app:app --host 127.0.0.1 --port 8000
```

- http://127.0.0.1:8000 → Vue 前端（已构建时；未构建则回退旧版页面）
- http://127.0.0.1:8000/docs → Swagger 接口文档（JS/CSS 随仓库托管在 `static/swagger/`，断网可用）
- http://127.0.0.1:8000/openapi.json → 接口定义原文，不依赖任何外部资源
- http://127.0.0.1:8000/files/&lt;文件名&gt; → Agent 生成的 Word / PPT 下载地址
- 地址请用 `127.0.0.1`：服务只监听 IPv4，`localhost` 可能解析到 `::1` 而连接失败

前端只负责展示和收集输入，对话、历史、流式全部走下面同一套 HTTP 接口。

### 普通对话 `POST /chat`

```bash
curl -X POST http://127.0.0.1:8000/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"u1\",\"message\":\"你好\"}"
```

```json
{"session_id":"u1","reply":"模型的回复"}
```

`session_id` 由调用方提供；第一次使用该 ID 时创建会话，之后同一 ID 的请求自动带上历史。不同 `session_id` 的会话互不影响。空消息返回 `400`。

### 流式对话 `POST /chat/stream`

请求体与 `/chat` 相同，响应为逐块返回的纯文本。

```bash
curl -N -X POST http://127.0.0.1:8000/chat/stream ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"u1\",\"message\":\"用一句话介绍 Python\"}"
```

流式输出结束后，完整的用户消息与助手回复会在同一会话里留存。

### Agent 对话 `POST /agent`

模型可以自主调用四种工具，最多循环 `CHATBOT_AGENT_MAX_STEPS`（默认 5）轮，然后给出最终回答：

| 工具 | 作用 | 说明 |
| --- | --- | --- |
| `search_web` | 联网搜索 | 需要最新信息时使用；**未配置 Key 时不会暴露给模型**，模型凭空调用也会被挡回 |
| `calculate` | 安全计算器 | 只解析数字与 `+ - * / // % **`，不执行任意代码 |
| `search_notes` | 项目知识库 | 检索 `backend/knowledge/*.md`，返回段落与 `notes://` 引用 |
| `generate_document` | 文档 / PPT 生成 | 把 Markdown 结构渲染成 `.docx` 或 `.pptx`，落盘到 `files/`，通过 `/files/<文件名>` 下载 |

```bash
curl -X POST http://127.0.0.1:8000/agent ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"u1\",\"message\":\"帮我算一下 (12+8)*3\"}"
```

```json
{
  "session_id": "u1",
  "reply": "60",
  "steps": [
    {
      "type": "calculator",
      "tool": "calculate",
      "query": "(12+8)*3",
      "count": 1,
      "status": "ok",
      "detail": "(12+8)*3 = 60",
      "duration_ms": 0
    }
  ],
  "sources": [],
  "trace_id": "8b340f3cb48a",
  "duration_ms": 1960
}
```

### Agent 实时轨迹 `POST /agent/stream`

请求体与 `/agent` 相同，响应为 SSE。事件顺序固定：每执行一个工具推送一组 `step_start` + `step_end`，随后用若干 `answer_delta` 逐字推送最终回答，最后推送 `done`（或 `error`）：

```bash
curl -N -X POST http://127.0.0.1:8000/agent/stream ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"u1\",\"message\":\"这个项目 Agent 最多几轮？\"}"
```

```text
data: {"event":"step_start","trace_id":"bdf3074b6e1a","step":{"type":"notes","tool":"search_notes","query":"Agent 最多几轮","status":"running"}}

data: {"event":"step_end","trace_id":"bdf3074b6e1a","step":{"type":"notes","tool":"search_notes","query":"Agent 最多几轮","count":3,"status":"ok","detail":"3 段命中","duration_ms":9}}

data: {"event":"answer_delta","trace_id":"bdf3074b6e1a","delta":"最多"}

data: {"event":"answer_delta","trace_id":"bdf3074b6e1a","delta":" 5 轮。"}

data: {"event":"done","trace_id":"bdf3074b6e1a","reply":"最多 5 轮。","steps":[...],"sources":[{"title":"项目知识库 · Agent 设计","url":"notes://02_agent.md"}],"duration_ms":3853}
```

设计要点：

- 工具失败（搜索异常、未配置 Key、无结果、非法表达式）不会返回 500，而是把错误信息作为工具结果交回模型，由模型决定如何回答；
- 工具清单按配置动态生成：没有搜索 Key 时不向模型暴露 `search_web`，少一轮注定失败的请求；
- 达到最大轮数后追加一条「请基于已有结果直接回答」的提示，并做最后一次不带工具的**流式**请求，保证一定收口；
- 用过工具后，最终回答单独走一次流式请求，逐段推 `answer_delta`，用户在工具执行完就能看到文字逐渐出现；
- `steps` 记录工具名、查询、状态、结果数量与耗时；`sources` 按 URL 去重，摘要截断到 500 字；
- 只有收到 `done` 后才把 user + assistant 写入历史，模型失败或客户端中途停止不会留下半轮记录。

### 健康检查 `GET /agent/health`

不发起真实模型请求，只回显当前配置，答辩演示前访问一次即可确认「密钥、工具、模型、知识库」都在位：

```json
{
  "status": "ok",
  "model": "glm-4-flash",
  "fallback_model": "",
  "api_key_configured": true,
  "search_enabled": false,
  "tools": ["calculate", "search_notes"],
  "agent_max_steps": 5,
  "llm_timeout": 45.0,
  "knowledge_docs": 3,
  "sessions": 5
}
```

### 会话管理

| 接口 | 作用 |
| --- | --- |
| `GET /sessions` | 返回全部会话 ID 列表 `{"sessions":["u1","u2"]}` |
| `GET /sessions/{session_id}/messages` | 按时间顺序返回消息记录；`?keyword=Pinia` 只返回包含关键词的消息 |
| `DELETE /sessions/{session_id}` | 删除会话及其全部消息（数据库级联） |

### 单词讲解 `POST /study/word`

```bash
curl -X POST http://127.0.0.1:8000/study/word ^
  -H "Content-Type: application/json" ^
  -d "{\"word\":\"apple\"}"
```

```json
{"word":"apple","explanation":"n. 苹果；例句：She ate an apple after lunch."}
```

专门的提示词让模型按「词性 + 中文释义 + 英文例句」作答，适合做单词卡片。

## 数据库设计

会话数据存放在 SQLite 文件（默认 `chat.db`，已加入 `.gitignore`），通过 **SQLAlchemy 2.0 ORM** 访问，共两张表。

```mermaid
erDiagram
    SESSIONS ||--o{ MESSAGES : contains

    sessions {
        TEXT id PK "会话标识，调用方传入"
        TEXT created_at "创建时间，UTC ISO 字符串"
        TEXT updated_at "最近写入时间"
    }

    messages {
        INTEGER id PK "自增主键，决定对话顺序"
        TEXT session_id FK "关联 sessions.id"
        TEXT role "user 或 assistant"
        TEXT content "消息正文"
        TEXT created_at "写入时间"
    }
```

| 要素 | 说明 |
| --- | --- |
| ORM 模型 | `Session` 与 `Message`，继承 `DeclarativeBase`，定义在 `session_store.py` 顶部 |
| 级联删除 | `Message.session_id` 带 `ForeignKey(ondelete="CASCADE")`，删除会话时消息自动清理 |
| 角色约束 | `CheckConstraint("role IN ('user','assistant')")` 数据库层面限制取值 |
| 索引 | `idx_messages_session(session_id, id)` 支持按会话顺序读取 |
| 外键开启 | SQLite 默认关闭外键，每次连接自动执行 `PRAGMA foreign_keys = ON` |
| 访问层 | `SessionStore` 类封装全部 ORM 操作，接口层只通过依赖注入拿实例，不直接接触 ORM |

## 单元测试

测试使用 `pytest` + FastAPI `TestClient`，通过 `app.dependency_overrides` 注入假模型客户端，不联网也能跑。

```bash
uv run pytest -q
uv run ruff check .
```

| 文件 | 覆盖内容 |
| --- | --- |
| `tests/unit/test_config.py` | 默认值解析、温度范围校验、`SecretStr` 脱敏 |
| `tests/unit/test_llm.py` | 请求参数、流式增量拼接、超时重试、备用模型降级、已输出后不重试 |
| `tests/unit/test_session_store.py` | ORM 层全方法：顺序、隔离、trim、级联删除、持久化 |
| `tests/integration/test_api_chat.py` | 同会话连续对话、不同会话历史隔离、单词讲解、空消息 400 |
| `tests/integration/test_api_sessions.py` | 会话列表、消息记录、删除、不存在返回 404 |
| `tests/integration/test_api_stream.py` | 模型收到 `stream=True`、流式逐块返回、完整回复落库 |
| `tests/unit/test_agent.py` | 四种工具调用、搜索异常降级、最大轮数收口、未知工具、空回复、未配 Key 隐藏搜索工具、最终回答流式增量、无工具时只请求一次 |
| `tests/integration/test_api_agent.py` | `/agent` 步骤/来源/轨迹落库、搜索失败降级、模型失败 502 且不留半轮历史、`/agent/stream` 的 `answer_delta` 与 `done`、健康检查接口 |
| `tests/unit/test_session_store.py` | 关键词过滤、通配符按字面处理、顺序与隔离 |
