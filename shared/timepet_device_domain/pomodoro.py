"""PomodoroSession 番茄钟（FR-009）：可独立运行，也可关联任务。"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

STATUS_FOCUSING = "focusing"
STATUS_BREAKING = "breaking"
STATUS_PAUSED = "paused"
STATUS_FINISHED = "finished"

POMODORO_STATUSES = (STATUS_FOCUSING, STATUS_BREAKING, STATUS_PAUSED, STATUS_FINISHED)


class PomodoroSession(AuditMixin, Base):
    __tablename__ = "pomodoro_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    focus_minutes: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    break_minutes: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    rounds_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=STATUS_FOCUSING, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
