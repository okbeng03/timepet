"""Provider 与场景路由端点（T123）：管理员专属、密钥脱敏。"""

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
from app.models.admin_data import ManagedProviderConfig, ManagedSceneRoute
from app.models.db import get_db
from app.security.auth import require_super_admin
from app.services.versioning import bump_version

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
    """Fernet 加密后保存引用，明文密钥不落库、不出现在响应中。"""

    if not secret:
        return ""
    digest = hashlib.sha256(settings.jwt_secret.encode("utf-8")).digest()
    fernet = Fernet(base64.urlsafe_b64encode(digest))
    return fernet.encrypt(secret.encode("utf-8")).decode("ascii")


def _public(item: ManagedProviderConfig) -> dict[str, Any]:
    return {
        "id": item.id,
        "kind": item.kind,
        "provider": item.provider,
        "base_url": item.base_url,
        "enabled": item.enabled,
    }


@router.get("")
def list_providers(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(ManagedProviderConfig)).scalars())
    return ok([_public(item) for item in items])


@router.post("")
def create_provider(
    request: ProviderCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    item = ManagedProviderConfig(
        kind=request.kind,
        provider=request.provider,
        base_url=request.base_url,
        api_key_ref=_encrypt(request.api_key),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    bump_version(db)
    return ok(_public(item))


@routes_router.put("")
def upsert_route(
    request: RouteCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    route = db.scalar(
        select(ManagedSceneRoute).where(ManagedSceneRoute.scene == request.scene)
    )
    if route is None:
        route = ManagedSceneRoute(**request.model_dump())
        db.add(route)
    else:
        route.config_id = request.config_id
        route.model = request.model
    db.commit()
    bump_version(db)
    return ok(
        {"id": route.id, "scene": route.scene, "config_id": route.config_id, "model": route.model}
    )


@routes_router.get("")
def list_routes(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_super_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(ManagedSceneRoute)).scalars())
    return ok(
        [
            {"id": item.id, "scene": item.scene, "config_id": item.config_id, "model": item.model}
            for item in items
        ]
    )
