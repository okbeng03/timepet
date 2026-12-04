"""LlmRecord（FR-021）：云端调用记录，供管理端评估标注。"""

from typing import Any

from sqlalchemy import JSON, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base, new_uuid

CAPABILITY_CHAT = "chat"
CAPABILITY_QA = "qa"
CAPABILITY_SEARCH = "search"
CAPABILITY_TASK_SPLIT = "task_split"
CAPABILITIES = (CAPABILITY_CHAT, CAPABILITY_QA, CAPABILITY_SEARCH, CAPABILITY_TASK_SPLIT)

VERDICT_PASS = "pass"
VERDICT_FILTERED = "filtered"
VERDICT_BLOCKED = "blocked"
VERDICTS = (VERDICT_PASS, VERDICT_FILTERED, VERDICT_BLOCKED)


class LlmRecord(AuditMixin, Base):
    """一次云端能力的调用记录；`device_record_id` 用于同步幂等。"""

    __tablename__ = "llm_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    device_record_id: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    user_id: Mapped[str | None] = mapped_column(String(36), index=True)
    session_id: Mapped[str | None] = mapped_column(String(36), index=True)
    capability: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_summary: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    response_summary: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    first_token_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    token_usage: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    safety_verdict: Mapped[str] = mapped_column(String(16), default=VERDICT_PASS, nullable=False)
    evaluation: Mapped[dict[str, Any] | None] = mapped_column(JSON)
