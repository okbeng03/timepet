"""全局配置版本：管理端任意配置写操作使版本 +1，设备按版本拉取增量。"""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

GLOBAL_VERSION_KEY = "global"


class GlobalVersion(Base):
    __tablename__ = "global_version"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
