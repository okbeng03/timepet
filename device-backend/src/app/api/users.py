"""`GET /api/users`：用户列表（唤醒词脱敏），最多 2 个（FR-001）。"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.db import get_db
from app.services.users import list_users, mask_wake_word

router = APIRouter()


@router.get("/users")
def read_users(db: Session = Depends(get_db)) -> dict[str, Any]:
    users = list_users(db)
    return ok(
        [
            {
                "id": user.id,
                "name": user.name,
                "wake_word_masked": mask_wake_word(user.wake_word),
                "level": user.level,
                "points_total": user.points_total,
            }
            for user in users
        ]
    )
