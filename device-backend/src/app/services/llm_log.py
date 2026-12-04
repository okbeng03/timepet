"""LlmRecord 落库服务（FR-021）：一次云端调用一条记录，幂等键为 device_record_id。"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import new_uuid
from app.models.llm_record import VERDICT_PASS, LlmRecord
from app.services.sync_hooks import enqueue_llm_record


def record(
    db: Session,
    *,
    user_id: str | None,
    session_id: str | None,
    capability: str,
    model: str,
    prompt_summary: str = "",
    response_summary: str = "",
    latency_ms: int = 0,
    first_token_ms: int = 0,
    token_usage: dict[str, Any] | None = None,
    safety_verdict: str = VERDICT_PASS,
) -> LlmRecord:
    """追加一条调用记录并立即提交，供断网时本地留存。"""

    item = LlmRecord(
        device_record_id=new_uuid(),
        user_id=user_id,
        session_id=session_id,
        capability=capability,
        model=model,
        prompt_summary=prompt_summary[:2000],
        response_summary=response_summary[:2000],
        latency_ms=max(0, latency_ms),
        first_token_ms=max(0, first_token_ms),
        token_usage=token_usage or {},
        safety_verdict=safety_verdict,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    enqueue_llm_record(db, item, capability=capability, model=model)
    return item


def list_records(
    db: Session, user_id: str | None = None, capability: str | None = None
) -> list[LlmRecord]:
    """按时间倒序列出记录，供管理端评估标注与联调。"""

    stmt = select(LlmRecord)
    if user_id is not None:
        stmt = stmt.where(LlmRecord.user_id == user_id)
    if capability is not None:
        stmt = stmt.where(LlmRecord.capability == capability)
    stmt = stmt.order_by(LlmRecord.created_at.desc())
    return list(db.execute(stmt).scalars())
