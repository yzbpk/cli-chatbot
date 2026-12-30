"""HTTP 请求与响应模型。

约定：所有 Pydantic 模型只在本模块定义，接口层与命令行入口都从这里导入，
避免出现“同一个结构在多个文件里各写一份”的情况。
"""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """普通对话与流式对话共用的请求体。"""

    # 调用方自己维护的会话编号，同一个 ID 的对话会共享上下文
    session_id: str = Field(min_length=1, description="调用方提供的会话 ID")
    # 用户输入；空白内容由接口层校验后返回 400
    message: str = Field(description="用户消息，空消息由接口返回 400")


class ChatResponse(BaseModel):
    """普通对话的响应体：原样带回会话 ID，便于前端继续对话。"""

    session_id: str
    reply: str


class Message(BaseModel):
    """会话中的一条消息，role 只会是 user 或 assistant。"""

    role: str = Field(description="user 或 assistant")
    content: str


class SessionMessages(BaseModel):
    """某个会话的完整消息记录，按发生顺序排列。"""

    session_id: str
    messages: list[Message]


class SessionList(BaseModel):
    """当前存在会话的 ID 列表。"""

    sessions: list[str]


class StudyWordRequest(BaseModel):
    """单词讲解请求体。"""

    word: str = Field(description="需要讲解的英文单词")


class StudyWordResponse(BaseModel):
    """单词讲解结果：词性、释义与例句组成的文本。"""

    word: str
    explanation: str


class AgentStep(BaseModel):
    """Agent 执行过程中的一步：搜索、计算或项目知识库查询。"""

    type: str = Field(default="search", description="search / calculator / notes / unknown")
    query: str = Field(default="", description="工具查询词或计算表达式")
    count: int = Field(default=0, ge=0, description="本次工具得到的有效结果条数")
    tool: str = Field(default="", description="工具名称，例如 search_web")
    status: str = Field(default="ok", description="ok / error / running")
    detail: str = Field(default="", description="结果摘要或错误说明")
    duration_ms: int = Field(default=0, ge=0, description="本步耗时（毫秒）")


class AgentSource(BaseModel):
    """Agent 引用的一条来源，前端渲染成可点击的链接。"""

    title: str = Field(default="", description="来源标题，可能为空")
    url: str = Field(description="来源地址，已按 URL 去重")


class AgentResponse(BaseModel):
    """Agent 对话响应：除回复外还返回工具调用步骤、来源与轨迹信息。"""

    session_id: str
    reply: str
    steps: list[AgentStep] = Field(default_factory=list, description="工具调用过程")
    sources: list[AgentSource] = Field(default_factory=list, description="去重后的来源列表")
    trace_id: str = Field(default="", description="本次 Agent 调用的轨迹 ID")
    duration_ms: int = Field(default=0, ge=0, description="本次 Agent 总耗时（毫秒）")


class AgentHealth(BaseModel):
    """Agent 自检信息：答辩演示前用它一眼确认模型、密钥与工具状态。"""

    status: str = Field(description="ok 表示服务可用")
    model: str = Field(description="当前使用的主模型")
    fallback_model: str = Field(default="", description="备用模型，空表示未配置")
    api_key_configured: bool = Field(description="是否配置了模型密钥")
    search_enabled: bool = Field(description="是否启用联网搜索工具")
    tools: list[str] = Field(default_factory=list, description="当前暴露给模型的工具名")
    agent_max_steps: int = Field(ge=1, description="Agent 最大工具轮数")
    llm_timeout: float = Field(gt=0, description="单次模型请求超时秒数")
    knowledge_docs: int = Field(default=0, ge=0, description="项目知识库文档数量")
    sessions: int = Field(default=0, ge=0, description="已有会话数量")
