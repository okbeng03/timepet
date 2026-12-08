"""Countdown 倒计时（FR-008/FR-009）：任务或番茄阶段各一个。"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

STATUS_RUNNING = "running"
STATUS_FINISHED = "finished"
STATUS_CANCELLED = "cancelled"

PHASE_FOCUS = "focus"
PHASE_BREAK = "break"

COUNTDOWN_STATUSES = (STATUS_RUNNING, STATUS_FINISHED, STATUS_CANCELLED)


class Countdown(AuditMixin, Base):
    __tablename__ = "countdowns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    pomodoro_session_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    # 番茄钟阶段标识；任务倒计时为空
    phase: Mapped[str | None] = mapped_column(String(8), nullable=True)
    total_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(16), default=STATUS_RUNNING, nullable=False, index=True
    )


def remaining_seconds(countdown: Countdown, now: datetime) -> int:
    """剩余秒数（向上取整，避免显示 00:00 却尚未结束）。"""

    delta = (countdown.ends_at - now).total_seconds()
    return max(0, int(delta + 0.999))
