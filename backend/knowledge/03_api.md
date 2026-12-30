# 接口与会话

## 主要接口

POST /chat 返回一次性回答；POST /chat/stream 返回 text/plain 分块；POST /agent 返回 reply、steps、sources、trace_id 与 duration_ms；POST /agent/stream 用 SSE 推送 Agent 轨迹，事件为 step_start、step_end、answer_delta、done 与 error。

GET /agent/health 是自检接口，返回 status、model、fallback_model、api_key_configured、search_enabled、tools、agent_max_steps、llm_timeout、knowledge_docs 与 sessions，不发起真实模型请求。

GET /sessions 返回会话 ID 列表；浏览器访问时返回前端页面。GET /sessions/{id}/messages 返回历史消息，可用 keyword 参数过滤当前会话中包含关键词的消息，顺序保持不变。DELETE /sessions/{id} 删除会话并级联删除消息。

POST /study/word 用于讲解英文单词。

## 数据表

sessions 表保存会话 ID、创建时间和更新时间；messages 表保存自增主键、session_id、role、content 和 created_at。session_id 是外键并带 ON DELETE CASCADE，idx_messages_session(session_id, id) 索引服务按会话读取。

## 错误码

400 表示空消息或参数非法；404 表示会话不存在；422 表示请求体校验失败；502 表示模型或 Agent 无法给出回答；503 表示未配置模型密钥。工具失败不会返回 5xx，而是作为工具结果回传模型。
