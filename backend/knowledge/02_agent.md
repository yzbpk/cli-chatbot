# Agent 设计

Agent 模式让模型自己决定是否调用工具。一轮请求会把 system 提示词、最近历史、本轮问题和工具定义一起发给模型；模型返回 tool_calls 时，后端执行工具，把结果以 role=tool 和对应 tool_call_id 回传，再请求模型，直到模型给出最终回答。

## 工具

search_web 用于最新信息、事实核查和用户明确要求联网的场景，返回标题、链接与摘要。calculate 用于算术表达式，只允许数字、括号和加减乘除、取余、幂，绝不执行任意代码。search_notes 用于回答项目自身的设计、运行方式和接口问题，返回项目知识库中的段落与 notes:// 引用。generate_document 把模型整理好的 Markdown 内容生成为可下载的 Word（docx）或 PPT（pptx），文件落在 files 目录并通过 /files/<文件名> 下载；用户要求写报告、总结、方案或做 PPT 时使用。

## 轮数与收口

Agent 最多执行 5 轮，由 CHATBOT_AGENT_MAX_STEPS 配置。超过上限后，后端追加“请基于已有搜索结果直接回答，不要再调用工具”，并做最后一次不带 tools 的请求，保证循环一定结束。

## 失败降级

工具异常、未知工具、空参数、未配置搜索 Key、搜索无结果，都会转成包含 error 字段的工具结果回传给模型，由模型向用户解释；接口不会因此返回 500。只有模型调用失败或最终回复为空时才返回 502。

未配置 CHATBOT_SEARCH_API_KEY 时，search_web 不会出现在工具清单里，模型不会调用一个注定失败的工具；即使模型凭空调用，后端也会直接回一条“工具未启用”的错误结果。

## 稳定性

每次模型请求都带 CHATBOT_LLM_TIMEOUT 超时（默认 45 秒）。超时、限流、连接失败与 5xx 会按 CHATBOT_LLM_MAX_RETRIES 重试，默认重试 1 次，重试前等待 CHATBOT_LLM_RETRY_BACKOFF 秒。配置了 CHATBOT_FALLBACK_MODEL 时，主模型重试后仍失败会自动切换备用模型；流式请求一旦已经开始输出就不再重试，避免重复文字。GET /agent/health 返回模型、备用模型、密钥是否配置、可用工具、知识库文档数与会话数，方便演示前自检。

## 可观测性

每个步骤记录工具名、查询、状态、耗时和结果数量；响应返回 trace_id 与总耗时。流式接口 /agent/stream 会先推送 step_start，再推送 step_end，然后用若干 answer_delta 逐字推送最终回答，最后推送 done，前端可以实时看到 Agent 正在搜索、计算或查知识库，以及文字逐渐出现的过程。
