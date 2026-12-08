"""Provider 与场景路由端点：直接维护共享设备配置表。"""

import base64
import hashlib
from typing import Any

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.response import ok
from app.models.db import get_db
from app.security.auth import require_super_admin
from app.services.versioning import bump_version
from timepet_core.context import actor_scope
from timepet_core.events import enqueue_event
from timepet_device_domain.provider import ProviderConfig, SceneModelRoute

router = APIRouter(prefix="/providers", tags=["providers"])
routes_router = APIRouter(prefix="/scene-routes", tags=["providers"])


class ProviderCreate(BaseModel):
    kind: str = Field(pattern="^(llm|search)$")
    provider: str = Field(min_length=1, max_length=64)
    base_url: str = Field(min_length=1, max_length=512)
    api_key: str = Field(default="", max_length=1024)


class RouteCreate(BaseModel):
    scene: str = Field(min_length=1, max_length=32)
    config_id: str = Field(min_length=1, max_length=36)
    model: str = Field(min_length=1, max_length=128)


def _encrypt(secret: str) -> str:
    if not secret:
        return ""
    digest = hashlib.sha256(settings.jwt_secret.encode("utf-8")).digest()
    fernet = Fernet(base64.urlsafe_b64encode(digest))
    return fernet.encrypt(secret.encode("utf-8")).decode("ascii")


def _public(item: ProviderConfig) -> dict[str, Any]:
    return {
        "id": item.id,
        "kind": item.kind,
        "provider": item.provider,
        "base_url": item.base_url or "",
        "enabled": item.enabled,
    }


@router.get("")
def list_providers(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(ProviderConfig)).scalars())
    return ok([_public(item) for item in items])


@router.post("")
def create_provider(
    request: ProviderCreate,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    actor = f"admin:{claims.get('sub', 'unknown')}"
    with actor_scope(actor):
        item = ProviderConfig(
            kind=request.kind,
            provider=request.provider,
            base_url=request.base_url,
            api_key_ref=_encrypt(request.api_key),
            created_by=actor,
            modified_by=actor,
        )
        db.add(item)
        db.flush()
        enqueue_event(db, event_type="providers_changed", payload={"id": item.id})
        db.commit()
        bump_version(db)
        db.refresh(item)
    return ok(_public(item))


@routes_router.put("")
def upsert_route(
    request: RouteCreate,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    actor = f"admin:{claims.get('sub', 'unknown')}"
    with actor_scope(actor):
        route = db.scalar(select(SceneModelRoute).where(SceneModelRoute.scene == request.scene))
        if route is None:
            route = SceneModelRoute(
                scene=request.scene,
                config_id=request.config_id,
                model=request.model,
                created_by=actor,
                modified_by=actor,
            )
            db.add(route)
        else:
            route.config_id = request.config_id
            route.model = request.model
        enqueue_event(db, event_type="providers_changed", payload={"scene": request.scene})
        db.commit()
        bump_version(db)
        db.refresh(route)
    return ok(
        {"id": route.id, "scene": route.scene, "config_id": route.config_id, "model": route.model}
    )


@routes_router.get("")
def list_routes(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(SceneModelRoute)).scalars())
    return ok(
        [
            {"id": item.id, "scene": item.scene, "config_id": item.config_id, "model": item.model}
            for item in items
        ]
    )
