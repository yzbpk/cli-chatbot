"""应用配置。

所有可变参数集中在 Settings 中，通过 CHATBOT_* 环境变量或 .env 文件覆盖，
代码中不出现任何硬编码的密钥或可变参数。
"""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """从环境变量（前缀 CHATBOT_）与 .env 文件读取的运行配置。"""

    model_config = SettingsConfigDict(
        env_prefix="CHATBOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    api_key: SecretStr = Field(description="大模型服务 API Key，仅在发起请求时解密使用")
    base_url: str = Field(default="https://api.openai.com/v1", description="OpenAI 兼容接口地址")
    model: str = Field(default="gpt-4o-mini", description="模型名称")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="采样温度，取值 0~2")
    system_prompt: str = Field(
        default=(
            "你是「智能式 AI 对话机器人」项目的助手。项目后端使用 FastAPI + SQLAlchemy + SQLite，"
            "前端使用 Vue 3 + Pinia + Vite；Agent 模式可调用联网搜索、安全计算器、项目知识库、"
            "文档与 PPT 生成四种工具。工具规则：问及本项目自身的设计、参数、接口或实现细节时，"
            "必须先调用 search_notes 查项目知识库；需要最新外部信息时调用 search_web；"
            "需要精确算术时调用 calculate；用户要求生成文档或 PPT 时调用 generate_document。"
            "回答中文、简洁、先给结论，不确定就直说，不要编造。"
        ),
        description="系统提示词",
    )
    max_history_messages: int = Field(
        default=20, ge=2, description="最多保留的历史消息条数（含 system 消息）"
    )
    db_path: str = Field(
        default="chat.db",
        description="SQLite 数据库文件路径；测试可传 ':memory:' 或临时目录下的文件",
    )
    search_api_key: SecretStr | None = Field(
        default=None,
        description="联网搜索 API Key；未配置时 Agent 降级为直接回答",
    )
    search_url: str = Field(
        default="https://open.bigmodel.cn/api/paas/v4/web_search",
        description="搜索接口地址；默认智谱 Web Search，也兼容 DeepSeek /v1/tools/search",
    )
    search_engine: str = Field(
        default="search_std",
        description="智谱搜索的引擎档位：search_std / search_pro / search_plus",
    )
    search_timeout: float = Field(
        default=20.0,
        ge=1.0,
        description="单次搜索请求的超时秒数",
    )
    agent_max_steps: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Agent 工具循环的最大轮数，超过后强制模型直接回答",
    )
    files_dir: str = Field(
        default="files",
        description="Agent 生成的 Word / PPT 文件落盘目录，由 /files 静态挂载提供下载",
    )
    access_token: SecretStr | None = Field(
        default=None,
        description="访问口令；配置后所有请求必须带 ?k=口令 或已授权的 cookie，用于公网临时分享",
    )
    llm_timeout: float = Field(
        default=45.0,
        ge=5.0,
        description="单次模型请求的超时秒数；超时后进入重试，避免界面无限等待",
    )
    llm_max_retries: int = Field(
        default=1,
        ge=0,
        le=3,
        description="超时、限流或连接失败时的额外重试次数；0 表示不重试",
    )
    llm_retry_backoff: float = Field(
        default=0.6,
        ge=0.0,
        description="重试前的等待秒数，按第几次重试线性递增",
    )
    fallback_model: str | None = Field(
        default=None,
        description="备用模型名称；主模型重试后仍失败时自动切换，留空表示不降级",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回进程内单例配置。

    测试中修改环境变量后需调用 ``get_settings.cache_clear()`` 再取配置，
    避免模块级缓存导致断言用到旧值。
    """
    return Settings()
