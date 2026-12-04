"""用户管理端点（T118）：录入校验与相近唤醒词提示。"""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.response import ok
from app.models.admin_data import (
    ManagedAlarm,
    ManagedLlmRecord,
    ManagedPointsRecord,
    ManagedTask,
    ManagedUsageLimit,
    ManagedUser,
    ManagedWakeAttempt,
)
from app.models.db import get_db
from app.security.auth import require_admin
from app.services.versioning import bump_version

router = APIRouter(prefix="/users", tags=["users"])
MAX_ACTIVE_USERS = 2


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    wake_word: str = Field(min_length=2, max_length=64)


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    wake_word: str | None = Field(default=None, max_length=64)
    active: bool | None = None


def _similarity(first: str, second: str) -> float:
    """字符重叠率；用于相近唤醒词提示（FR-019）。"""

    if not first or not second:
        return 0.0
    left, right = set(first), set(second)
    return len(left & right) / max(1, len(left | right))


@router.get("")
def list_users(
    db: Session = Depends(get_db), _claims: dict[str, Any] = Depends(require_admin)
) -> dict[str, Any]:
    users = list(db.execute(select(ManagedUser)).scalars())
    return ok(
        [
            {
                "id": item.id,
                "name": item.name,
                "wake_word": item.wake_word,
                "active": item.active,
            }
            for item in users
        ]
    )


@router.post("")
def create_user(
    request: UserCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    users = list(db.execute(select(ManagedUser)).scalars())
    if sum(1 for item in users if item.active) >= MAX_ACTIVE_USERS:
        raise ConflictError(f"最多只能启用 {MAX_ACTIVE_USERS} 个用户，请先停用其他用户")

    for existing in users:
        if _similarity(existing.wake_word, request.wake_word) >= 0.8:
            raise ConflictError("唤醒词与已有用户相近，请换一个")
    user = ManagedUser(name=request.name, wake_word=request.wake_word)
    db.add(user)
    db.commit()
    db.refresh(user)
    bump_version(db)
    return ok({"id": user.id, "name": user.name, "wake_word": user.wake_word})


@router.put("/{user_id}")
def update_user(
    user_id: str,
    request: UserUpdate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    user = db.get(ManagedUser, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    if request.active is True and not user.active:
        active_count = sum(
            1
            for item in db.execute(select(ManagedUser)).scalars()
            if item.active and item.id != user_id
        )
        if active_count >= MAX_ACTIVE_USERS:
            raise ConflictError(f"最多只能启用 {MAX_ACTIVE_USERS} 个用户，请先停用其他用户")
    if request.name is not None:
        user.name = request.name
    if request.wake_word is not None:
        user.wake_word = request.wake_word
    if request.active is not None:
        user.active = request.active
    db.commit()
    db.refresh(user)
    bump_version(db)
    return ok(
        {
            "id": user.id,
            "name": user.name,
            "wake_word": user.wake_word,
            "active": user.active,
        }
    )


@router.delete("/{user_id}")
def delete_user(
    user_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    user = db.get(ManagedUser, user_id)
    if user is None:
        raise NotFoundError("用户不存在")

    for model in (
        ManagedTask,
        ManagedAlarm,
        ManagedPointsRecord,
        ManagedUsageLimit,
        ManagedWakeAttempt,
    ):
        db.query(model).where(model.user_id == user_id).delete(synchronize_session=False)
    db.query(ManagedLlmRecord).where(ManagedLlmRecord.user_id == user_id).update(
        {ManagedLlmRecord.user_id: None}, synchronize_session=False
    )
    db.delete(user)
    db.commit()
    bump_version(db)
    return ok({"id": user_id})
