"""ConversationTurn（FR-034）：一轮对话的用户消息、意图与结果。"""

from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"
ROLES = (ROLE_USER, ROLE_ASSISTANT)

SOURCE_WAKE = "wake"
SOURCE_FOLLOW_UP = "follow_up"
SOURCE_API = "api"
SOURCES = (SOURCE_WAKE, SOURCE_FOLLOW_UP, SOURCE_API)


class ConversationTurn(AuditMixin, Base):
    """会话中的单轮记录；wake_attempts/llm_records 只做审计关联。"""

    __tablename__ = "conversation_turns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text)
    intent: Mapped[str | None] = mapped_column(String(64))
    capability: Mapped[str | None] = mapped_column(String(32))
    slots: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source: Mapped[str] = mapped_column(String(16), default=SOURCE_WAKE, nullable=False)
    matched_phrase: Mapped[str | None] = mapped_column(String(64))
    wake_attempt_id: Mapped[str | None] = mapped_column(String(36))
    llm_record_id: Mapped[str | None] = mapped_column(String(36))
    verdict: Mapped[str | None] = mapped_column(String(16))
    failed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
