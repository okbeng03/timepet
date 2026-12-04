"""同步协议端点：上行接收、配置下发、同步状态（T125，sync-api 契约）。"""

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import UnauthorizedError
from app.models.admin_data import (
    ManagedComponent,
    ManagedProviderConfig,
    ManagedSceneRoute,
    ManagedTheme,
    ManagedUiSchema,
    ManagedUsageLimit,
    ManagedUser,
)
from app.models.db import get_db
from app.models.sync_inbox import SyncInbox
from app.services.versioning import current_version

router = APIRouter(prefix="/sync", tags=["sync"])

ALLOWED_ENTITY_TYPES = {
    "task",
    "countdown",
    "pomodoro",
    "points_record",
    "memory",
    "llm_record",
    "wake_attempt",
    "usage_usage",
    "user_points",
    "ui_schema",
}


async def require_device_token(x_device_token: str = Header(default="")) -> None:
    """设备长期令牌鉴权（D9）。"""

    if x_device_token != settings.device_token:
        raise UnauthorizedError("设备令牌无效")


class SyncItem(BaseModel):
    entity_type: str = Field(min_length=1, max_length=32)
    entity_id: str = Field(min_length=1, max_length=64)
    op: Literal["upsert", "delete"] = "upsert"
    payload: dict[str, Any] = Field(default_factory=dict)
    updated_at: str = Field(min_length=1, max_length=40)


class SyncUpsertRequest(BaseModel):
    items: list[SyncItem] = Field(min_length=1, max_length=100)


def idempotency_key(item: SyncItem) -> str:
    return f"{item.entity_type}/{item.entity_id}/{item.updated_at}"


@router.post("/upsert")
def upsert(
    payload: SyncUpsertRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_device_token),
) -> dict[str, Any]:
    """接收设备上行；幂等键重复投递返回首次结果。"""

    accepted: list[str] = []
    rejected: list[dict[str, str]] = []

    for item in payload.items:
        if item.entity_type not in ALLOWED_ENTITY_TYPES:
            rejected.append({"entity_id": item.entity_id, "reason": "unknown_entity_type"})
            continue

        key = idempotency_key(item)
        existing = db.scalar(select(SyncInbox).where(SyncInbox.idempotency_key == key))
        if existing is not None:
            accepted.append(item.entity_id)
            continue

        db.add(
            SyncInbox(
                idempotency_key=key,
                entity_type=item.entity_type,
                entity_id=item.entity_id,
                op=item.op,
                payload=json.dumps(item.payload, ensure_ascii=False),
            )
        )
        accepted.append(item.entity_id)

    db.commit()
    return {"accepted": accepted, "rejected": rejected}


@router.get("/pull", response_model=None)
def pull(
    since_version: int = 0,
    db: Session = Depends(get_db),
    _: None = Depends(require_device_token),
) -> Response | dict[str, Any]:
    """下发增量配置；无增量返回 304。"""

    version = current_version(db)
    if since_version >= version:
        return Response(status_code=304)

    users = list(
        db.execute(select(ManagedUser).where(ManagedUser.active.is_(True))).scalars()
    )
    schema = db.scalar(select(ManagedUiSchema).where(ManagedUiSchema.active.is_(True)))
    theme_names = (schema.definition.get("themes") or ["default"]) if schema else ["default"]
    theme = db.scalar(select(ManagedTheme).where(ManagedTheme.name == theme_names[0]))
    components = list(db.execute(select(ManagedComponent)).scalars())
    limits = list(db.execute(select(ManagedUsageLimit)).scalars())
    providers = list(db.execute(select(ManagedProviderConfig)).scalars())
    routes = list(db.execute(select(ManagedSceneRoute)).scalars())

    return {
        "version": version,
        "users": [
            {"id": item.id, "name": item.name, "wake_word": item.wake_word}
            for item in users
        ],
        "usage_limits": [
            {
                "user_id": item.user_id,
                "daily_chat_seconds": item.daily_chat_seconds,
                "daily_chat_count": item.daily_chat_count,
                "closing_script": item.closing_script,
            }
            for item in limits
        ],
        "ui": {
            "schema": (
                {
                    "version": schema.version,
                    "name": schema.name,
                    "definition": schema.definition,
                    "origin": schema.origin,
                    "parent_version": schema.parent_version,
                }
                if schema
                else None
            ),
            "theme": (
                {"name": theme.name, "version": theme.version, "tokens": theme.tokens}
                if theme
                else None
            ),
            "components": [
                {
                    "id": item.id,
                    "key": item.key,
                    "name": item.name,
                    "level": item.level,
                    "path": item.path,
                    "panels": item.panels,
                    "version": str(item.version),
                    "enabled": item.enabled,
                }
                for item in components
            ],
        },
        "points_rules": {},
        "pomodoro_config": {},
        "providers": {
            "llm": [
                {
                    "id": item.id,
                    "kind": item.kind,
                    "provider": item.provider,
                    "base_url": item.base_url,
                    "api_key_ref": item.api_key_ref,
                    "enabled": item.enabled,
                }
                for item in providers
                if item.kind == "llm"
            ],
            "search": [
                {
                    "id": item.id,
                    "kind": item.kind,
                    "provider": item.provider,
                    "base_url": item.base_url,
                    "api_key_ref": item.api_key_ref,
                    "enabled": item.enabled,
                }
                for item in providers
                if item.kind == "search"
            ],
        },
        "scene_routes": [
            {"scene": item.scene, "config_id": item.config_id, "model": item.model}
            for item in routes
        ],
    }


@router.post("/ack")
def ack(
    payload: dict[str, list[str]],
    _: None = Depends(require_device_token),
) -> dict[str, bool]:
    """LLM 记录送达回执（评估结果不回写设备）。"""

    del payload
    return {"ok": True}


def sync_status(db: Session) -> dict[str, Any]:
    """同步水位与接收计数（供 /sync/status 与 /admin/api/sync/status 复用）。"""

    inbox_count = db.scalar(select(func.count()).select_from(SyncInbox)) or 0
    return {"version": current_version(db), "inbox_count": int(inbox_count), "entities": {}}


@router.get("/status")
def status(
    db: Session = Depends(get_db),
    _: None = Depends(require_device_token),
) -> dict[str, Any]:
    return sync_status(db)
