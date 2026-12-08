# 后端（FastAPI + SQLAlchemy + Agent）

## 启动

```bash
uv sync
uv run uvicorn chatbot.api.app:app --port 8000
```

打开 http://127.0.0.1:8000（Vue 前端，需先在 `frontend/` 执行 `npm run build`）或 http://127.0.0.1:8000/docs。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/chat` | 普通对话 |
| POST | `/chat/stream` | 流式对话 |
| POST | `/agent` | Agent 循环（可联网搜索），返回 `reply`、`steps`、`sources` |
| GET | `/sessions` | 会话 ID 列表（浏览器访问时返回前端页面） |
| GET | `/sessions/{id}/messages` | 会话消息 |
| DELETE | `/sessions/{id}` | 删除会话 |
| POST | `/study/word` | 单词讲解 |

## 测试

```bash
uv run pytest
uv run ruff check .
```

## 配置

复制 `.env.example` 为 `.env`，填入你的 API key；联网搜索还需要 `CHATBOT_SEARCH_API_KEY`（不填也能对话，只是搜不到网页）：

```bash
cp .env.example .env
```

**必须在 `backend/` 目录下执行以上命令。**
