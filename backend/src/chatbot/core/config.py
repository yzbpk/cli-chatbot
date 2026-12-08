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
    system_prompt: str = Field(default="你是一个乐于助人的中文助手。", description="系统提示词")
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
        default="https://api.deepseek.com/v1/tools/search",
        description="搜索接口地址，响应格式需与 DeepSeek /v1/tools/search 一致",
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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回进程内单例配置。

    测试中修改环境变量后需调用 ``get_settings.cache_clear()`` 再取配置，
    避免模块级缓存导致断言用到旧值。
    """
    return Settings()
