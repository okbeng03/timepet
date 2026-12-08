"""PointsRecord 积分流水（FR-014/FR-016）：只追加不改写。"""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

REASON_TASK_FULL = "task_full"
REASON_TASK_EARLY_COMPLETE = "task_early_complete"
REASON_TASK_PARTICIPANT = "task_participant"
REASON_TASK_MAKEUP = "task_makeup"
REASON_ADMIN_ADJUST = "admin_adjust"

REASONS = (
    REASON_TASK_FULL,
    REASON_TASK_EARLY_COMPLETE,
    REASON_TASK_PARTICIPANT,
    REASON_TASK_MAKEUP,
    REASON_ADMIN_ADJUST,
)


class PointsRecord(AuditMixin, Base):
    __tablename__ = "points_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(24), nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)


class PointsRule(AuditMixin, Base):
    """时长 → 分值与连续完成奖励（FR-014）；不设难度维度（CHK036）。"""

    __tablename__ = "points_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    duration_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, unique=True, index=True
    )
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    streak_bonus: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
