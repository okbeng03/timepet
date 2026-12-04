"""同步上行钩子（T127）：关键业务事件写入 SyncQueue，由 SyncEngine 批量推送。"""

from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.services.sync_queue import SyncEngine


class _HasId(Protocol):
    id: str


def _enqueue(db: Session, entity_type: str, entity_id: str, payload: dict[str, Any]) -> None:
    SyncEngine.enqueue(
        db,
        entity_type,
        entity_id,
        {"updated_at": utcnow().isoformat(), "payload": payload},
    )


def enqueue_llm_record(
    db: Session, record: _HasId, *, capability: str = "", model: str = ""
) -> None:
    _enqueue(
        db,
        "llm_record",
        record.id,
        {"device_record_id": record.id, "capability": capability, "model": model},
    )


def enqueue_wake_attempt(db: Session, attempt: Any) -> None:
    _enqueue(
        db,
        "wake_attempt",
        getattr(attempt, "id", ""),
        {
            "user_id": getattr(attempt, "user_id", None),
            "outcome": getattr(attempt, "outcome", ""),
            "matched_phrase": getattr(attempt, "matched_phrase", ""),
        },
    )


def enqueue_usage_usage(db: Session, limit: Any) -> None:
    _enqueue(
        db,
        "usage_usage",
        str(getattr(limit, "user_id", "")),
        {
            "user_id": getattr(limit, "user_id", None),
            "used_count_today": getattr(limit, "used_count_today", 0),
            "used_seconds_today": getattr(limit, "used_seconds_today", 0),
        },
    )


def enqueue_user_points(db: Session, user_id: str, balance: int) -> None:
    _enqueue(db, "user_points", user_id, {"user_id": user_id, "balance": balance})


def enqueue_upgrade_schema(db: Session, user_id: str, schema: Any) -> None:
    _enqueue(
        db,
        "ui_schema",
        str(getattr(schema, "version", 1)),
        {
            "origin": "device_upgrade",
            "user_id": user_id,
            "version": getattr(schema, "version", 1),
            "parent_version": getattr(schema, "parent_version", None),
            "definition": getattr(schema, "definition", {}),
        },
    )
