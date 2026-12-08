"""按会话查看对话轮次与关联 LLM 记录（共享设备表）。"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.response import ok
from app.models.admin_data import LlmEvaluation
from app.models.db import get_db
from app.security.auth import require_admin
from timepet_device_domain.conversation import Conversation
from timepet_device_domain.conversation_turn import ConversationTurn
from timepet_device_domain.llm_record import LlmRecord

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _summary(
    item: Conversation, turn_count: int, last_interaction_at: Any = None
) -> dict[str, Any]:
    latest = last_interaction_at or item.last_interaction_at
    return {
        "id": item.id,
        "user_id": item.user_id,
        "topic": item.topic,
        "status": item.status,
        "close_reason": item.close_reason,
        "summary": item.summary,
        "started_at": _iso(item.started_at),
        "last_interaction_at": _iso(latest),
        "turn_count": turn_count,
    }


def _llm_record(db: Session, item: LlmRecord | None) -> dict[str, Any] | None:
    if item is None:
        return None
    evaluation = db.scalar(
        select(LlmEvaluation).where(LlmEvaluation.record_id == item.device_record_id)
    )
    return {
        "id": item.id,
        "device_record_id": item.device_record_id,
        "capability": item.capability,
        "model": item.model,
        "prompt_summary": item.prompt_summary,
        "response_summary": item.response_summary,
        "safety_verdict": item.safety_verdict,
        "evaluation": (
            {"label": evaluation.label, "note": evaluation.note} if evaluation else None
        ),
    }


@router.get("")
def list_conversations(
    user_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    stmt = select(Conversation)
    if user_id:
        stmt = stmt.where(Conversation.user_id == user_id)
    if status:
        stmt = stmt.where(Conversation.status == status)
    items = list(
        db.execute(
            stmt.order_by(
                Conversation.last_interaction_at.desc(), Conversation.created_at.desc()
            ).limit(max(1, min(limit, 200)))
        ).scalars()
    )
    if not items:
        return ok([])

    ids = [item.id for item in items]
    stats: dict[str, tuple[int, Any]] = {
        str(row[0]): (int(row[1]), row[2])
        for row in db.execute(
            select(
                ConversationTurn.conversation_id,
                func.count(),
                func.max(ConversationTurn.created_at),
            )
            .where(ConversationTurn.conversation_id.in_(ids))
            .group_by(ConversationTurn.conversation_id)
        ).all()
    }

    def _latest(item: Conversation) -> Any:
        stat = stats.get(item.id)
        if stat is None or stat[1] is None:
            return item.last_interaction_at
        if item.last_interaction_at is None or stat[1] > item.last_interaction_at:
            return stat[1]
        return item.last_interaction_at

    return ok(
        [
            _summary(item, stats.get(item.id, (0, None))[0], _latest(item))
            for item in items
        ]
    )


@router.get("/{conversation_id}")
def read_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    item = db.get(Conversation, conversation_id)
    if item is None:
        raise NotFoundError("会话不存在")

    turns = list(
        db.execute(
            select(ConversationTurn)
            .where(ConversationTurn.conversation_id == conversation_id)
            .order_by(ConversationTurn.created_at.asc(), ConversationTurn.id.asc())
        ).scalars()
    )
    record_ids = [turn.llm_record_id for turn in turns if turn.llm_record_id]
    records: dict[str, LlmRecord] = {}
    if record_ids:
        records = {
            record.device_record_id: record
            for record in db.execute(
                select(LlmRecord).where(LlmRecord.device_record_id.in_(record_ids))
            ).scalars()
        }

    latest_turn = max(
        (turn.created_at for turn in turns if turn.created_at is not None), default=None
    )
    payload = _summary(item, len(turns), latest_turn)
    payload["turns"] = [
        {
            "id": turn.id,
            "role": turn.role,
            "text": turn.text,
            "raw_text": turn.raw_text,
            "intent": turn.intent,
            "capability": turn.capability,
            "slots": turn.slots,
            "source": turn.source,
            "matched_phrase": turn.matched_phrase,
            "verdict": turn.verdict,
            "failed": turn.failed,
            "latency_ms": turn.latency_ms,
            "occurred_at": _iso(turn.created_at),
            "llm_record": _llm_record(db, records.get(turn.llm_record_id or "")),
        }
        for turn in turns
    ]
    return ok(payload)
