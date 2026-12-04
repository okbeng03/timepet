"""会话窗口（FR-034）：间隔 ≤5 分钟且话题一致复用，否则关闭并生成摘要。"""

from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import utcnow
from app.models.conversation import (
    REASON_GAP,
    REASON_TOPIC_CHANGE,
    STATUS_ACTIVE,
    STATUS_CLOSED,
    Conversation,
)
from app.models.conversation_turn import ROLE_USER, SOURCE_WAKE, ConversationTurn

CONVERSATION_GAP_SECONDS = settings.conversation_gap_seconds


def close_conversation(
    conversation: Conversation, *, reason: str, summary: str | None = None
) -> Conversation:
    """关闭会话并保留摘要（摘要注入后续上下文）。"""

    conversation.status = STATUS_CLOSED
    conversation.close_reason = reason
    if summary is not None:
        conversation.summary = summary[:2000]
    elif not conversation.summary:
        conversation.summary = f"围绕{conversation.topic}的对话"
    session = Session.object_session(conversation)
    if session is not None:
        session.commit()
    return conversation


def resolve_conversation(
    db: Session,
    user_id: str,
    topic: str,
    *,
    now: datetime | None = None,
    gap_seconds: int | None = None,
) -> Conversation:
    """取得或新建当前会话；同话题且在窗口内直接复用并刷新最后交互时间。"""

    current = now or utcnow()
    gap = settings.conversation_gap_seconds if gap_seconds is None else gap_seconds
    latest = db.execute(
        select(Conversation)
        .where(Conversation.user_id == user_id, Conversation.status == STATUS_ACTIVE)
        .order_by(Conversation.last_interaction_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if latest is not None:
        elapsed = (current - latest.last_interaction_at).total_seconds()
        if latest.topic == topic and 0 <= elapsed <= gap:
            latest.last_interaction_at = current
            db.commit()
            db.refresh(latest)
            return latest
        reason = REASON_TOPIC_CHANGE if latest.topic != topic else REASON_GAP
        close_conversation(latest, reason=reason)

    conversation = Conversation(
        user_id=user_id,
        topic=topic,
        started_at=current,
        last_interaction_at=current,
        status=STATUS_ACTIVE,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def active_conversation(
    db: Session,
    user_id: str,
    topic: str = "chat",
    *,
    now: datetime | None = None,
    gap_seconds: int | None = None,
) -> Conversation | None:
    """当前是否存在可续接的活跃会话；不再依赖是否命中唤醒词。"""

    current = now or utcnow()
    gap = settings.conversation_gap_seconds if gap_seconds is None else gap_seconds
    conversation = db.execute(
        select(Conversation)
        .where(
            Conversation.user_id == user_id,
            Conversation.status == STATUS_ACTIVE,
            Conversation.topic == topic,
        )
        .order_by(Conversation.last_interaction_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if conversation is None:
        return None
    elapsed = (current - conversation.last_interaction_at).total_seconds()
    if not 0 <= elapsed <= gap:
        return None
    return conversation


def append_turn(
    db: Session,
    conversation: Conversation,
    *,
    user_id: str,
    role: str,
    text: str,
    raw_text: str | None = None,
    intent: str | None = None,
    capability: str | None = None,
    slots: dict[str, Any] | None = None,
    source: str = SOURCE_WAKE,
    matched_phrase: str | None = None,
    wake_attempt_id: str | None = None,
    llm_record_id: str | None = None,
    verdict: str | None = None,
    failed: bool = False,
    latency_ms: int = 0,
) -> ConversationTurn:
    """追加一轮记录并刷新会话活跃时间；超限时压缩旧轮次。"""

    turn = ConversationTurn(
        conversation_id=conversation.id,
        user_id=user_id,
        role=role,
        text=text[:2000],
        raw_text=raw_text[:2000] if raw_text is not None else None,
        intent=intent,
        capability=capability,
        slots=slots or {},
        source=source,
        matched_phrase=matched_phrase,
        wake_attempt_id=wake_attempt_id,
        llm_record_id=llm_record_id,
        verdict=verdict,
        failed=failed,
        latency_ms=max(0, latency_ms),
    )
    db.add(turn)
    conversation.last_interaction_at = utcnow()
    db.commit()
    db.refresh(turn)
    _compact_turns(db, conversation)
    return turn


def recent_turns(
    db: Session, conversation_id: str, *, limit: int | None = None
) -> list[ConversationTurn]:
    """按时间正序取最近的对话轮次。"""

    count = settings.conversation_history_turns if limit is None else limit
    rows = db.execute(
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.created_at.desc(), ConversationTurn.id.desc())
        .limit(count)
    ).scalars()
    items = list(rows)
    return list(reversed(items))


def history_context(db: Session, conversation_id: str | None) -> str:
    """旧轮次摘要 + 最近轮次，作为 `之前的对话` 注入 prompt。"""

    if conversation_id is None:
        return ""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        return ""
    parts: list[str] = []
    if conversation.summary:
        parts.append(f"摘要：{conversation.summary[:1000]}")
    for turn in recent_turns(db, conversation_id):
        speaker = "用户" if turn.role == ROLE_USER else "TimePet"
        parts.append(f"{speaker}：{turn.text[:300]}")
    return "\n".join(parts)[:3000]


def _compact_turns(db: Session, conversation: Conversation) -> None:
    """轮次过多时把最旧的一批压进会话摘要，避免 prompt 无限增长。"""

    limit = max(4, settings.conversation_history_turns * 2)
    turns = db.execute(
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation.id)
        .order_by(ConversationTurn.created_at.asc(), ConversationTurn.id.asc())
    ).scalars()
    items = list(turns)
    if len(items) <= limit:
        return
    oldest = items[: len(items) - limit]
    lines = []
    for turn in oldest:
        speaker = "用户" if turn.role == ROLE_USER else "TimePet"
        lines.append(f"{speaker}：{turn.text[:200]}")
    compacted = "；".join(lines)[:2000]
    base = conversation.summary or ""
    conversation.summary = f"{base}\n{compacted}".strip()[:2000]
    db.execute(delete(ConversationTurn).where(ConversationTurn.id.in_([t.id for t in oldest])))
    db.commit()
