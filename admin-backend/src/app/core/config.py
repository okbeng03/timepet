"""管理端运行时配置（pydantic-settings，前缀 TIMEPET_）。"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TIMEPET_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TimePet Admin"
    db_url: str = "sqlite:///./admin.db"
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
