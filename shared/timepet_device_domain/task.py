"""Task 任务与九态状态机（FR-007/FR-008/FR-032，CHK014）。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

STATUS_PENDING = "pending"
STATUS_REMINDER_UNCONFIRMED = "reminder_unconfirmed"
STATUS_IN_PROGRESS = "in_progress"
STATUS_TIME_ENDED = "time_ended"
STATUS_ENDED_UNCONFIRMED = "ended_unconfirmed"
STATUS_COMPLETED = "completed"
STATUS_RESCHEDULED = "rescheduled"
STATUS_CANCELLED = "cancelled"
STATUS_EXTENDED = "extended"

EXECUTION_STANDARD = "standard"
EXECUTION_POMODORO = "pomodoro"

TASK_STATUSES = (
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_IN_PROGRESS,
    STATUS_TIME_ENDED,
    STATUS_ENDED_UNCONFIRMED,
    STATUS_COMPLETED,
    STATUS_RESCHEDULED,
    STATUS_CANCELLED,
    STATUS_EXTENDED,
)

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_PENDING: frozenset({STATUS_REMINDER_UNCONFIRMED}),
    STATUS_REMINDER_UNCONFIRMED: frozenset(
        {STATUS_IN_PROGRESS, STATUS_RESCHEDULED, STATUS_CANCELLED}
    ),
    STATUS_IN_PROGRESS: frozenset(
        {STATUS_TIME_ENDED, STATUS_CANCELLED, STATUS_COMPLETED}
    ),
    STATUS_TIME_ENDED: frozenset(
        {STATUS_COMPLETED, STATUS_EXTENDED, STATUS_ENDED_UNCONFIRMED}
    ),
    STATUS_ENDED_UNCONFIRMED: frozenset({STATUS_COMPLETED, STATUS_EXTENDED}),
    STATUS_COMPLETED: frozenset(),
    STATUS_RESCHEDULED: frozenset(),
    STATUS_CANCELLED: frozenset(),
    STATUS_EXTENDED: frozenset(),
}


class InvalidTaskTransition(ValueError):
    """非法任务状态迁移。"""


def can_transition(current: str, target: str) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


def transition_task(task: "Task", target: str) -> "Task":
    """严格按九态迁移；非法迁移抛错且不改状态。"""

    if not can_transition(task.status, target):
        raise InvalidTaskTransition(f"不允许 {task.status} → {target}")
    task.status = target
    return task


class Task(AuditMixin, Base):
    """某个用户的计划事项；改期/延期复制新纪录并关联原纪录。"""

    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    parent_task_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    points_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default=STATUS_PENDING, nullable=False, index=True
    )
    execution_mode: Mapped[str] = mapped_column(
        String(16), default=EXECUTION_STANDARD, nullable=False, index=True
    )
    remark: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 预提醒/重提醒的节流时间，避免每秒 tick 重复播报
    last_reminder_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
