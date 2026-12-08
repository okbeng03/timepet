"""Alarm 闹钟（FR-006）：单次/每天/工作日/周末，可贪睡。"""

from datetime import datetime, time

from sqlalchemy import Boolean, DateTime, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

REPEAT_ONCE = "once"
REPEAT_DAILY = "daily"
REPEAT_WEEKDAY = "weekday"
REPEAT_WEEKEND = "weekend"

REPEAT_RULES = (REPEAT_ONCE, REPEAT_DAILY, REPEAT_WEEKDAY, REPEAT_WEEKEND)


class Alarm(AuditMixin, Base):
    __tablename__ = "alarms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    trigger_time: Mapped[time] = mapped_column(Time, nullable=False)
    repeat_rule: Mapped[str] = mapped_column(String(16), default=REPEAT_ONCE, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # 下次触发时刻；重启恢复时按规则重建（FR-025）
    next_trigger_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, index=True
    )
