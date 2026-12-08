"""Conversation（FR-034）：会话窗口与关闭摘要。"""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid, utcnow

STATUS_ACTIVE = "active"
STATUS_CLOSED = "closed"

REASON_GAP = "gap"
REASON_TOPIC_CHANGE = "topic_change"
REASON_LIMIT = "limit"
REASON_MANUAL = "manual"


class Conversation(AuditMixin, Base):
    """相邻交互间隔或话题变化决定生命周期；关闭时压缩摘要。"""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(32), default="chat", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    last_interaction_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=STATUS_ACTIVE, nullable=False, index=True
    )
    close_reason: Mapped[str | None] = mapped_column(String(32))
    summary: Mapped[str | None] = mapped_column(String(2000))
