"""同步协议端点：上行接收、配置下发、同步状态（T125，sync-api 契约）。"""

import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import UnauthorizedError
from app.models.db import get_db
from app.models.sync_inbox import SyncInbox
from app.services.sync_apply import apply_inbox_item
from app.services.versioning import current_version
from timepet_device_domain.provider import ProviderConfig, SceneModelRoute
from timepet_device_domain.ui import ComponentRegistration, Theme, UiSchema
from timepet_device_domain.usage_limit import UsageLimit
from timepet_device_domain.user import User

router = APIRouter(prefix="/sync", tags=["sync"])
logger = logging.getLogger(__name__)


def _deprecated(response: Response) -> None:
    response.headers["Deprecation"] = "true"
    response.headers["Warning"] = '299 - "shared database mode: sync endpoints are legacy"'


ALLOWED_ENTITY_TYPES = {
    "task",
    "countdown",
    "pomodoro",
    "points_record",
    "memory",
    "llm_record",
    "conversation",
    "conversation_turn",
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
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_device_token),
) -> dict[str, Any]:
    """兼容旧设备上行；共享库模式下只做幂等留痕与必要字段应用。"""

    _deprecated(response)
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

        inbox = SyncInbox(
            idempotency_key=key,
            entity_type=item.entity_type,
            entity_id=item.entity_id,
            op=item.op,
            payload=json.dumps(item.payload, ensure_ascii=False),
        )
        db.add(inbox)
        db.flush()
        try:
            # 单条落库失败只回滚该条，保留 SyncInbox 供排查，不让整批上行失败。
            with db.begin_nested():
                apply_inbox_item(db, inbox)
        except Exception:  # noqa: BLE001 - 坏数据不能阻塞设备同步队列
            logger.exception("sync apply failed for %s/%s", item.entity_type, item.entity_id)
        accepted.append(item.entity_id)

    db.commit()
    return {"accepted": accepted, "rejected": rejected}


@router.get("/pull", response_model=None)
def pull(
    response: Response,
    since_version: int = 0,
    db: Session = Depends(get_db),
    _: None = Depends(require_device_token),
) -> Response | dict[str, Any]:
    """兼容旧配置下发；共享库模式下两端已直接读取同一批表。"""

    _deprecated(response)
    version = current_version(db)
    if since_version >= version:
        not_modified = Response(status_code=304)
        _deprecated(not_modified)
        return not_modified

    users = list(
        db.execute(
            select(User).where(User.active.is_(True), User.deleted_at.is_(None))
        ).scalars()
    )
    schema = db.scalar(select(UiSchema).where(UiSchema.active.is_(True)))
    theme_names = (schema.definition.get("themes") or ["default"]) if schema else ["default"]
    theme = db.scalar(select(Theme).where(Theme.name == theme_names[0]))
    components = list(db.execute(select(ComponentRegistration)).scalars())
    limits = list(db.execute(select(UsageLimit)).scalars())
    providers = list(db.execute(select(ProviderConfig)).scalars())
    routes = list(db.execute(select(SceneModelRoute)).scalars())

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
    response: Response,
    _: None = Depends(require_device_token),
) -> dict[str, bool]:
    """旧回执端点：共享库模式下无需回写。"""

    _deprecated(response)
    del payload
    return {"ok": True}


def sync_status(db: Session) -> dict[str, Any]:
    """同步水位与接收计数（供 /sync/status 与 /admin/api/sync/status 复用）。"""

    inbox_count = db.scalar(select(func.count()).select_from(SyncInbox)) or 0
    return {"version": current_version(db), "inbox_count": int(inbox_count), "entities": {}}


@router.get("/status")
def status(
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_device_token),
) -> dict[str, Any]:
    _deprecated(response)
    return sync_status(db)
