"""UsageLimit（FR-027）：每日聊天限额配置与当日用量。"""

from datetime import date

from sqlalchemy import Date, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import Base, utcnow

DEFAULT_CLOSING_SCRIPT = "今天就聊到这里，我们去做任务吧"


class UsageLimit(Base):
    """每用户一行；未配置（字段为 null）即不限制。"""

    __tablename__ = "usage_limits"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    daily_chat_seconds: Mapped[int | None] = mapped_column(Integer)
    daily_chat_count: Mapped[int | None] = mapped_column(Integer)
    used_seconds_today: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    used_count_today: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reset_date: Mapped[date] = mapped_column(Date, default=lambda: utcnow().date(), nullable=False)
    closing_script: Mapped[str | None] = mapped_column(String(512))
