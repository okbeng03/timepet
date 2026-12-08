"""管理端运行时配置（pydantic-settings，前缀 TIMEPET_）。"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DB_PATH = ROOT / "data" / "timepet.db"
DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_PATH}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TIMEPET_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TimePet Admin"
    db_url: str = DEFAULT_DB_URL
    log_level: str = "INFO"

    jwt_secret: str = "change-me-in-production"
    jwt_ttl_hours: int = 24

    device_token: str = "dev-device-token"

    default_admin_user: str = "parent"
    default_admin_password: str = "Timepet123"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
