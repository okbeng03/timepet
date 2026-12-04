"""提示词版本端点（T122）：版本链、激活与对比。"""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.response import ok
from app.core.seed_safety_cases import seed_safety_cases
from app.models.admin_data import PromptVersion
from app.models.db import get_db
from app.security.auth import require_admin
from app.services.versioning import bump_version

router = APIRouter(prefix="/prompts", tags=["prompts"])


class PromptCreate(BaseModel):
    scope: str = Field(min_length=1, max_length=32)
    content: str = Field(min_length=1, max_length=4000)


def _view(item: PromptVersion) -> dict[str, Any]:
    return {
        "id": item.id,
        "scope": item.scope,
        "version": item.version,
        "content": item.content,
        "active": item.active,
    }


def _ensure_seeded(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(PromptVersion)) == 0:
        seed_safety_cases(db)


@router.get("")
def list_prompts(
    scope: str | None = None,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _ensure_seeded(db)
    stmt = select(PromptVersion)
    if scope:
        stmt = stmt.where(PromptVersion.scope == scope)
    items = list(db.execute(stmt.order_by(PromptVersion.version.desc())).scalars())
    return ok([_view(item) for item in items])


@router.post("")
def create_prompt(
    request: PromptCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _ensure_seeded(db)
    latest = db.scalar(
        select(PromptVersion)
        .where(PromptVersion.scope == request.scope)
        .order_by(PromptVersion.version.desc())
        .limit(1)
    )
    version = (int(latest.version) + 1) if latest is not None else 1
    item = PromptVersion(
        scope=request.scope, version=version, content=request.content, active=False
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    bump_version(db)
    return ok(_view(item))


@router.post("/{prompt_id}/activate")
def activate_prompt(
    prompt_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    item = db.get(PromptVersion, prompt_id)
    if item is None:
        raise NotFoundError("提示词版本不存在")
    for other in db.execute(
        select(PromptVersion).where(PromptVersion.scope == item.scope)
    ).scalars():
        other.active = False
    item.active = True
    db.commit()
    bump_version(db)
    return ok(_view(item))
