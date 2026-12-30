# 项目概览

智能式 AI 对话机器人是一个从 CLI 逐步演进到 FastAPI、SQLite、Vue 3 与 Agent Loop 的课程项目。它保留了普通对话、流式对话和会话历史，并增加了可以调用工具的 Agent 模式。

## 技术栈

后端使用 Python 3.12、FastAPI、SQLAlchemy 2.0 ORM、SQLite、pydantic-settings、pytest 与 ruff，依赖由 uv 管理。前端使用 Vue 3、Vite 6、Vue Router、Pinia、marked 与 DOMPurify。

## 运行方式

开发态由 Vite 在 5173 提供页面，并把 /api 代理到 8000；生产态执行 npm run build 后，由 FastAPI 托管 frontend/dist，访问 http://127.0.0.1:8000 即可使用完整应用。

## 目录结构

backend/src/chatbot/api 放路由与 SPA 托管；services 放模型、Agent、搜索与知识库；repositories 放会话存储；models 放请求响应模型；core 放配置。frontend/src 按 router、stores、api、views、components 分层。
