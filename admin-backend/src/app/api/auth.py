"""管理端认证端点（FR-019）。"""

import logging
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import UnauthorizedError
from app.core.response import ok
from app.models.admin_user import AdminUser
from app.models.db import get_db
from app.security.auth import create_access_token, require_admin
from app.security.password import verify_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """登录；失败仅记录日志，不锁定账户（FR-019）。"""

    user = db.scalar(select(AdminUser).where(AdminUser.username == payload.username))
    if user is None or not verify_password(payload.password, user.password_hash):
        logger.warning("admin login failed username=%s", payload.username)
        raise UnauthorizedError("账号或密码不正确")

    token = create_access_token(user.username, user.role)
    return ok({"access_token": token, "role": user.role})


@router.get("/me")
def me(claims: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    return ok({"username": claims.get("sub"), "role": claims.get("role")})
