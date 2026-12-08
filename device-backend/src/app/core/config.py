"""设备端运行时配置（pydantic-settings，前缀 TIMEPET_）。"""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DB_PATH = ROOT / "data" / "timepet.db"
DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_PATH}"


class Settings(BaseSettings):
    """环境变量驱动的配置；未设置时使用开发默认值。"""

    model_config = SettingsConfigDict(
        env_prefix="TIMEPET_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TimePet Device"
    db_url: str = DEFAULT_DB_URL
    log_level: str = "INFO"
    # 总调试开关：自动放开浏览器麦克风调试通道并打开详细日志
    debug: bool = False

    voice_enabled: bool = False
    # 开发调试：允许浏览器麦克风经 /ws/debug/mic 灌入 ASR（生产保持 False）
    debug_browser_mic: bool = False
    # 语音链路（Phase 4）：模型路径留空时语音管线降级，不影响本地时间管理
    vosk_model_path: str = ""
    sample_rate: int = 16000
    audio_input_device: str = "default"
    audio_chunk_bytes: int = 3200
    piper_binary: str = "piper"
    piper_model_path: str = ""
    audio_sink_command: str = "aplay -q -r 22050 -f S16_LE -t raw -"
    # 播报出口：auto=有 piper 用本机声卡否则交给浏览器；backend/browser/off 强制指定
    tts_mode: str = "auto"
    # 播报期打断二次确认（FR-035，后台可配）
    interrupt_timeout_seconds: float = 5.0
    # 云端 AI（FR-037）：默认百炼 OpenAI 兼容端点 + qwen3.7-flash
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_model: str = "qwen3.7-flash-2026-07-15"
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("TIMEPET_LLM_API_KEY", "DASHSCOPE_API_KEY"),
    )
    # 首字 20s / 整体 60s：超时按失败处理，friendly 提示不静默
    llm_first_token_timeout_seconds: float = 20.0
    llm_timeout_seconds: float = 60.0
    memory_limit: int = 50
    conversation_gap_seconds: int = 300
    # 注入 prompt 的最近对话轮数（更早的轮次压缩进 Conversation.summary）
    conversation_history_turns: int = 12
    # 联网检索（Tavily）：API Key 也可用全局 TAVILY_API_KEY，无需 TIMEPET_ 前缀
    search_base_url: str = "https://api.tavily.com/search"
    search_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("TIMEPET_SEARCH_API_KEY", "TAVILY_API_KEY"),
    )
    search_depth: str = "basic"
    search_max_results: int = 5
    # 所在地城市：用于天气等位置相关问题；请求级 location 可覆盖
    location_city: str = Field(
        default="",
        validation_alias=AliasChoices("TIMEPET_LOCATION_CITY", "TIMEPET_CITY"),
    )
    # 检索域名黑名单（默认空，不按域名拦截），逗号分隔；后续逐步积累
    search_domain_blacklist: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """缓存设置实例，测试可通过 `get_settings.cache_clear()` 重置。"""

    return Settings()


settings = get_settings()
