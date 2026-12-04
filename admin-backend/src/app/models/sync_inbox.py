"""同步接收记录：按幂等键去重，保留上行原始条目供后续实体应用。"""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base, new_uuid


class SyncInbox(AuditMixin, Base):
    __tablename__ = "sync_inbox"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[str] = mapped_column(String(64), index=True)
    op: Mapped[str] = mapped_column(String(16), default="upsert")
    payload: Mapped[str] = mapped_column(Text, default="{}")
