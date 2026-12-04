"""SQLAlchemy 2.x 声明式基类与审计字段（管理库）。"""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """返回 naive UTC 时间（SQLite 友好）。"""

    return datetime.now(UTC).replace(tzinfo=None)


def new_uuid() -> str:
    """实体主键：UUID4 字符串。"""

    return str(uuid4())


class Base(DeclarativeBase):
    """所有管理端实体的声明式基类。"""


class AuditMixin:
    """统一审计时间戳。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
