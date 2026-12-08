"""WakeAttempt 唤起尝试记录（FR-030）：只存识别文本与判定元数据，不落音频。"""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

OUTCOME_SUCCESS = "success"
OUTCOME_NO_MATCH = "no_match"
OUTCOME_FALSE_ACCEPT = "false_accept"
OUTCOME_AMBIGUOUS = "ambiguous"

OUTCOMES = (OUTCOME_SUCCESS, OUTCOME_NO_MATCH, OUTCOME_FALSE_ACCEPT, OUTCOME_AMBIGUOUS)

CONTEXT_STANDBY = "standby"
CONTEXT_FOLLOW_UP = "follow_up"
CONTEXT_PENDING_CONFIRM = "pending_confirm"
CONTEXT_UNKNOWN = "unknown"
CONTEXTS = (CONTEXT_STANDBY, CONTEXT_FOLLOW_UP, CONTEXT_PENDING_CONFIRM, CONTEXT_UNKNOWN)


class WakeAttempt(AuditMixin, Base):
    """一次待机期疑似唤起的判定结果。"""

    __tablename__ = "wake_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    # 并发歧义时未确定用户，允许为空
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, default=None)
    matched_phrase: Mapped[str] = mapped_column(String(64), default="")
    utterance_text: Mapped[str | None] = mapped_column(Text, default=None)
    outcome: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    context: Mapped[str] = mapped_column(
        String(16), default=CONTEXT_UNKNOWN, nullable=False, index=True
    )
    similarity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    nearest_wake_word: Mapped[str | None] = mapped_column(String(64))
    had_command: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
