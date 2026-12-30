# 多阶段构建：阶段一编译前端，阶段二只保留运行时需要的东西
#
#   docker build -t cli-chatbot .
#   docker run -p 8000:8000 -e CHATBOT_API_KEY=你的Key -v chatbot-data:/app/data cli-chatbot
#
# 镜像内保持与仓库一致的目录结构（backend/ 与 frontend/dist 并列）：
# app.py 按 ``parents[4] / frontend / dist`` 找前端产物，
# notes.py 按 ``parents[3] / knowledge`` 找知识库，因此这里用可编辑安装，
# 让 chatbot 包仍然指向 /app/backend/src/chatbot，两处相对路径才对得上。

# ---------- 阶段一：构建前端 ----------
FROM node:20-alpine AS frontend

WORKDIR /build
# 先只拷依赖清单，依赖没变时这一层可以命中缓存
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ---------- 阶段二：运行时 ----------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CHATBOT_DB_PATH=/app/data/chat.db \
    CHATBOT_FILES_DIR=/app/data/files

WORKDIR /app/backend

# 依赖仍以 backend/pyproject.toml 为准，容器里用 pip 装（本地开发用 uv）
COPY backend/ ./
RUN pip install --no-cache-dir -e .

COPY --from=frontend /build/dist /app/frontend/dist

RUN mkdir -p /app/data/files
VOLUME ["/app/data"]

EXPOSE 8000
# 容器内必须监听 0.0.0.0，否则宿主机端口映射进不来
CMD ["uvicorn", "chatbot.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
