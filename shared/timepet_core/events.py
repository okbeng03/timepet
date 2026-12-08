"""跨进程实时事件 outbox：admin 写入，device 发布到 WS。"""

from typing import Any

from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from .database import AuditMixin, Base, new_uuid, utcnow


class OutboxEvent(AuditMixin, Base):
    __tablename__ = "core_outbox_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    published_at: Mapped[str | None] = mapped_column(String(40), nullable=True)


def enqueue_event(
    db: Session,
    *,
    event_type: str,
    payload: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> OutboxEvent:
    event = OutboxEvent(
        event_type=event_type,
        user_id=user_id,
        payload=payload or {},
        created_by="system:admin",
        modified_by="system:admin",
    )
    db.add(event)
    return event


def mark_published(db: Session, event: OutboxEvent) -> None:
    event.published = True
    event.published_at = utcnow().isoformat()
    db.commit()
