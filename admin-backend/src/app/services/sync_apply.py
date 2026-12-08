"""设备上行事件应用到共享领域表（同一 SQLite 库，不再写 admin 镜像）。"""

import json
from datetime import datetime
from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import Session

from app.models.sync_inbox import SyncInbox
from timepet_device_domain.conversation import Conversation
from timepet_device_domain.conversation_turn import ConversationTurn
from timepet_device_domain.llm_record import LlmRecord
from timepet_device_domain.wake_attempt import WakeAttempt

MODEL_BY_ENTITY = {
    "conversation": Conversation,
    "conversation_turn": ConversationTurn,
    "llm_record": LlmRecord,
    "wake_attempt": WakeAttempt,
}

OUTCOME_BY_KIND = {
    "intent": "success",
    "misfire": "false_accept",
    "miss": "no_match",
    "ambiguous": "ambiguous",
}

DATE_FIELDS = {"started_at", "last_interaction_at", "created_at"}


def _payload(item: SyncInbox) -> dict[str, Any]:
    try:
        value = json.loads(item.payload or "{}")
    except (TypeError, ValueError):
        return {}
    if not isinstance(value, dict):
        return {}
    inner = value.get("payload")
    return inner if isinstance(inner, dict) else value


def _normalize(entity_type: str, data: dict[str, Any], entity_id: str) -> dict[str, Any]:
    values = dict(data)
    for key in DATE_FIELDS:
        if key in values and isinstance(values[key], str):
            try:
                values[key] = datetime.fromisoformat(values[key])
            except ValueError:
                values.pop(key)
    if entity_type == "wake_attempt":
        if "outcome" not in values and values.get("kind") in OUTCOME_BY_KIND:
            values["outcome"] = OUTCOME_BY_KIND[values["kind"]]
        if "matched_phrase" not in values and values.get("wake_word"):
            values["matched_phrase"] = values["wake_word"]
    if entity_type == "llm_record":
        if "device_record_id" not in values:
            values["device_record_id"] = str(values.get("id") or entity_id)
        values.setdefault("capability", "chat")
        values.setdefault("model", "demo")
    return values


def apply_inbox_item(db: Session, item: SyncInbox) -> None:
    model = MODEL_BY_ENTITY.get(item.entity_type)
    if model is None:
        return

    existing = db.get(model, item.entity_id)
    if item.op == "delete":
        if existing is not None:
            db.delete(existing)
        return

    values = _normalize(item.entity_type, _payload(item), item.entity_id)
    values.pop("id", None)
    values.pop("updated_at", None)

    columns = {column.name: column for column in model.__table__.columns}
    cleaned: dict[str, Any] = {}
    for key, value in values.items():
        column = columns.get(key)
        if column is None:
            continue
        if isinstance(value, (dict, list)) and not isinstance(column.type, JSON):
            continue
        cleaned[key] = value

    if existing is None:
        for key, column in columns.items():
            if (
                key != "id"
                and not column.nullable
                and column.default is None
                and column.server_default is None
                and cleaned.get(key) is None
            ):
                return
    values = cleaned

    if existing is None:
        db.add(model(id=item.entity_id, **values))
    else:
        for key, value in values.items():
            setattr(existing, key, value)
