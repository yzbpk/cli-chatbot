# 智能式AI对话机器人

> **第七次作业（Vue）就在当前分支**：班级作业提交板
>
> - 代码位置：[`frontend/src/App.vue`](frontend/src/App.vue)（单文件实现，未拆组件、未接后端）
> - 启动：`cd frontend` → `npm install` → `npm run dev` → 打开 http://localhost:5173
> - 功能：提交进度与完成率、按作业类型统计、表单校验与错误提示、备注 100 字计数、记录列表 / 删除 / 清空、卡片式响应式样式

用 Python 编写的大模型对话程序：既可以在命令行里聊天，也可以作为 FastAPI 服务提供 HTTP 接口，支持多轮会话、流式输出与 SQLite 会话持久化。

配置统一由 `pydantic-settings` 管理，所有可变参数均可通过 `.env` 覆盖，代码中不硬编码任何密钥。项目用 `uv` + `pyproject.toml` 统一管理依赖与工具配置。

## 目录结构

```
cli-chatbot/
├── backend/                  # 后端（FastAPI + SQLAlchemy ORM）
│   ├── src/chatbot/          # 后端源代码
│   ├── tests/                # 后端测试
│   ├── pyproject.toml        # 后端依赖与工具配置
│   ├── uv.lock               # 后端依赖锁文件
│   └── .env.example          # 后端环境变量示例
├── frontend/                 # 前端（Vue 3 + Vite，第七次作业）
│   ├── src/App.vue           # 班级作业提交板（全部实现都在这里）
│   ├── package.json          # 前端依赖
│   └── vite.config.js        # Vite 配置
└── README.md                 # 本文件
```

## 配置说明

所有可变参数都定义在 `src/chatbot/core/config.py` 的 `Settings` 里，运行时通过 `CHATBOT_*` 环境变量或 `.env` 覆盖，代码中不硬编码。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CHATBOT_API_KEY` | 无（必填） | 大模型服务 API Key，使用 `SecretStr` 接收，打印配置时自动脱敏 |
| `CHATBOT_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容接口地址 |
| `CHATBOT_MODEL` | `gpt-4o-mini` | 模型名称 |
| `CHATBOT_TEMPERATURE` | `0.7` | 采样温度，超出 0~2 抛 `ValidationError` |
| `CHATBOT_SYSTEM_PROMPT` | `你是一个乐于助人的中文助手。` | 系统提示词 |
| `CHATBOT_MAX_HISTORY_MESSAGES` | `20` | 每次请求携带的历史消息条数上限 |
| `CHATBOT_DB_PATH` | `chat.db` | SQLite 数据库文件路径 |

```bash
copy .env.example .env   # Windows PowerShell
# 编辑 .env，填入 CHATBOT_API_KEY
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
npm install                                      # 安装依赖
npm run dev                                      # 启动开发服务器
```

打开 http://localhost:5173 能看到「班级作业提交板」，功能与实现说明见 [`frontend/README.md`](frontend/README.md)。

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

- http://127.0.0.1:8000 → 网页版聊天界面（水墨风）
- http://127.0.0.1:8000/docs → 自动生成的 Swagger 接口文档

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

### 会话管理

| 接口 | 作用 |
| --- | --- |
| `GET /sessions` | 返回全部会话 ID 列表 `{"sessions":["u1","u2"]}` |
| `GET /sessions/{session_id}/messages` | 按时间顺序返回消息记录 |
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
| `tests/unit/test_llm.py` | 假客户端断言模型参数、流式增量拼接 |
| `tests/unit/test_session_store.py` | ORM 层全方法：顺序、隔离、trim、级联删除、持久化 |
| `tests/integration/test_api_chat.py` | 同会话连续对话、不同会话历史隔离、单词讲解、空消息 400 |
| `tests/integration/test_api_sessions.py` | 会话列表、消息记录、删除、不存在返回 404 |
| `tests/integration/test_api_stream.py` | 模型收到 `stream=True`、流式逐块返回、完整回复落库 |
