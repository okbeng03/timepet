"""JWT 签发与鉴权依赖（会话有效期 1 天，绝对过期）。"""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import Header

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError

ALGORITHM = "HS256"
ALLOWED_ROLES = {"parent", "admin"}


def create_access_token(username: str, role: str) -> str:
    expire = datetime.now(UTC) + timedelta(hours=settings.jwt_ttl_hours)
    payload = {"sub": username, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = jwt.decode(
            token, settings.jwt_secret, algorithms=[ALGORITHM]
        )
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("登录已过期，请重新登录") from exc
    return payload


async def require_admin(authorization: str = Header(default="")) -> dict[str, Any]:
    """解析 Bearer Token 并校验角色。"""

    if not authorization.startswith("Bearer "):
        raise UnauthorizedError()

    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise UnauthorizedError()

    payload = decode_access_token(token)
    if payload.get("role") not in ALLOWED_ROLES:
        raise ForbiddenError()
    return payload


async def require_super_admin(authorization: str = Header(default="")) -> dict[str, Any]:
    """API Key 等敏感配置仅 admin 角色可读写（FR-036）。"""

    payload = await require_admin(authorization)
    if payload.get("role") != "admin":
        raise ForbiddenError("仅管理员可操作该配置")
    return payload
