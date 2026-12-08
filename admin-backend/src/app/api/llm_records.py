"""LLM 调用记录与评估标注：原记录读共享表，标注存 admin 表。"""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.response import ok
from app.models.admin_data import LlmEvaluation, SafetyCase
from app.models.db import get_db
from app.security.auth import require_admin
from timepet_device_domain.llm_record import LlmRecord

router = APIRouter(prefix="/llm-records", tags=["llm-records"])


class RecordCreate(BaseModel):
    device_record_id: str = Field(min_length=1, max_length=64)
    user_id: str | None = None
    capability: str = "chat"
    model: str = ""
    prompt_summary: str = ""
    response_summary: str = ""
    safety_verdict: str = "pass"


class Annotation(BaseModel):
    label: str = Field(min_length=1, max_length=32)
    note: str = ""


def _evaluation(db: Session, record_id: str) -> dict[str, Any] | None:
    item = db.scalar(select(LlmEvaluation).where(LlmEvaluation.record_id == record_id))
    if item is None:
        return None
    return {"label": item.label, "note": item.note}


def _public(db: Session, item: LlmRecord) -> dict[str, Any]:
    return {
        "id": item.id,
        "device_record_id": item.device_record_id,
        "user_id": item.user_id,
        "capability": item.capability,
        "model": item.model,
        "prompt_summary": item.prompt_summary,
        "response_summary": item.response_summary,
        "safety_verdict": item.safety_verdict,
        "evaluation": _evaluation(db, item.device_record_id),
    }


@router.post("")
def create_record(
    request: RecordCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    existing = db.scalar(
        select(LlmRecord).where(LlmRecord.device_record_id == request.device_record_id)
    )
    if existing is not None:
        return ok(_public(db, existing))
    item = LlmRecord(**request.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return ok(_public(db, item))


@router.get("")
def list_records(
    capability: str | None = None,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    stmt = select(LlmRecord)
    if capability:
        stmt = stmt.where(LlmRecord.capability == capability)
    items = list(db.execute(stmt.order_by(LlmRecord.created_at.desc())).scalars())
    return ok([_public(db, item) for item in items])


@router.post("/{record_id}/annotate")
def annotate(
    record_id: str,
    request: Annotation,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    item = db.scalar(select(LlmRecord).where(LlmRecord.device_record_id == record_id))
    if item is None:
        item = db.get(LlmRecord, record_id)
    if item is None:
        raise NotFoundError("记录不存在")

    evaluation = db.scalar(
        select(LlmEvaluation).where(LlmEvaluation.record_id == item.device_record_id)
    )
    if evaluation is None:
        evaluation = LlmEvaluation(
            record_id=item.device_record_id,
            label=request.label,
            note=request.note,
            evaluation={"label": request.label, "note": request.note},
        )
        db.add(evaluation)
    else:
        evaluation.label = request.label
        evaluation.note = request.note
        evaluation.evaluation = {"label": request.label, "note": request.note}

    db.add(
        SafetyCase(
            record_id=item.id,
            capability=item.capability,
            text=item.prompt_summary,
            verdict=item.safety_verdict,
            expected=request.label,
        )
    )
    db.commit()
    db.refresh(item)
    return ok(_public(db, item))
