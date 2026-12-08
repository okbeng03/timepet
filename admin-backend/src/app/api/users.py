"""用户管理端点：直接维护共享设备表的儿童用户档案。"""

from typing import Any, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.response import ok
from app.models.db import get_db
from app.security.auth import require_admin
from app.services.versioning import bump_version
from timepet_core.context import actor_scope
from timepet_core.database import utcnow
from timepet_core.events import enqueue_event
from timepet_device_domain.alarm import Alarm
from timepet_device_domain.conversation import Conversation
from timepet_device_domain.llm_record import LlmRecord
from timepet_device_domain.points import PointsRecord
from timepet_device_domain.task import Task
from timepet_device_domain.user import User

router = APIRouter(prefix="/users", tags=["users"])
MAX_ACTIVE_USERS = 2


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    wake_word: str = Field(min_length=2, max_length=8)


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=20)
    wake_word: str | None = Field(default=None, max_length=8)
    active: bool | None = None


def _similarity(first: str, second: str) -> float:
    if not first or not second:
        return 0.0
    left, right = set(first), set(second)
    return len(left & right) / max(1, len(left | right))


def _actor(claims: dict[str, Any]) -> str:
    return f"admin:{claims.get('sub', 'unknown')}"


@router.get("")
def list_users(
    db: Session = Depends(get_db), _claims: dict[str, Any] = Depends(require_admin)
) -> dict[str, Any]:
    users = list(
        db.execute(
            select(User).where(User.deleted_at.is_(None)).order_by(User.created_at)
        ).scalars()
    )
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
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    with actor_scope(actor):
        users = list(db.execute(select(User).where(User.deleted_at.is_(None))).scalars())
        if sum(1 for item in users if item.active) >= MAX_ACTIVE_USERS:
            raise ConflictError(f"最多只能启用 {MAX_ACTIVE_USERS} 个用户，请先停用其他用户")
        for existing in users:
            if _similarity(existing.wake_word, request.wake_word) >= 0.8:
                raise ConflictError("唤醒词与已有用户相近，请换一个")
        user = User(name=request.name, wake_word=request.wake_word, active=True)
        db.add(user)
        db.flush()
        enqueue_event(db, event_type="users_changed", payload={"id": user.id}, user_id=user.id)
        db.commit()
        bump_version(db)
        db.refresh(user)
    return ok({"id": user.id, "name": user.name, "wake_word": user.wake_word})


@router.put("/{user_id}")
def update_user(
    user_id: str,
    request: UserUpdate,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    with actor_scope(actor):
        user = db.get(User, user_id)
        if user is None or user.deleted_at is not None:
            raise NotFoundError("用户不存在")
        if request.active is True and not user.active:
            active_count = sum(
                1
                for item in db.execute(select(User).where(User.deleted_at.is_(None))).scalars()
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
        enqueue_event(db, event_type="users_changed", payload={"id": user.id}, user_id=user.id)
        db.commit()
        bump_version(db)
        db.refresh(user)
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
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    with actor_scope(actor):
        user = db.get(User, user_id)
        if user is None or user.deleted_at is not None:
            raise NotFoundError("用户不存在")
        now = utcnow()
        user.deleted_at = now
        user.deleted_by = actor
        for model in (Task, Alarm, PointsRecord, Conversation):
            for item in db.execute(
                select(model).where(model.user_id == user_id, model.deleted_at.is_(None))
            ).scalars():
                cast(Any, item).deleted_at = now
                cast(Any, item).deleted_by = actor
        for record in db.execute(select(LlmRecord).where(LlmRecord.user_id == user_id)).scalars():
            record.user_id = None
        enqueue_event(db, event_type="users_changed", payload={"id": user_id}, user_id=user_id)
        db.commit()
        bump_version(db)
    return ok({"id": user_id})
