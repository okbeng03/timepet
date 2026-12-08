"""User 用户（≤2，FR-001）；档案/唤醒词/宠物形象偏好由管理端下发。"""

from typing import Any

from sqlalchemy import JSON, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

DEFAULT_AVATAR_REF = "pet"
DEFAULT_REMINDER_WINDOWS: list[dict[str, str]] = [
    {"start": "12:00", "end": "13:00"},
    {"start": "19:00", "end": "20:00"},
]


def default_reminder_windows() -> list[dict[str, str]]:
    """默认每日过期任务提醒时段：中午与晚上（FR-029）。"""

    return [dict(window) for window in DEFAULT_REMINDER_WINDOWS]


class User(AuditMixin, Base):
    """儿童使用者；最多 2 个，唤醒词互异。"""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(20), nullable=False)
    # 2–4 个汉字；不依赖预设词库（CHK033）
    wake_word: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    avatar_ref: Mapped[str] = mapped_column(String(64), default=DEFAULT_AVATAR_REF)
    points_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    reminder_windows: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=default_reminder_windows, nullable=False
    )
