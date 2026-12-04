"""SQLAlchemy 2.x 声明式基类与审计字段。"""

from datetime import UTC, datetime, timedelta, tzinfo
from uuid import uuid4

from sqlalchemy import DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """返回 naive UTC 时间（SQLite 友好，避免时区混用）。"""

    return datetime.now(UTC).replace(tzinfo=None)


def localnow() -> datetime:
    """返回带本地时区偏移的当前时间；面向用户的时钟播报使用。"""

    return datetime.now().astimezone()


def _local_tz() -> tzinfo:
    tz = datetime.now().astimezone().tzinfo
    assert tz is not None
    return tz


def local_to_utc_naive(value: datetime) -> datetime:
    """把本地墙钟时间转成 naive UTC；aware 时间按自身时区换算。"""

    aware = value if value.tzinfo is not None else value.replace(tzinfo=_local_tz())
    return aware.astimezone(UTC).replace(tzinfo=None)


def utc_naive_to_local(value: datetime) -> datetime:
    """把 naive UTC 转成不带 tzinfo 的本地墙钟时间，用于展示。"""

    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.astimezone(_local_tz()).replace(tzinfo=None)


def normalize_datetime(value: datetime) -> datetime:
    """API 入参归一化：aware 按偏移换算，naive 按设备本地墙钟解释。"""

    return local_to_utc_naive(value)


def local_day_bounds_utc(value: datetime) -> tuple[datetime, datetime]:
    """给定 naive UTC 时刻，返回其本地自然日对应的 naive UTC 起止时间。"""

    local_day = utc_naive_to_local(value).date()
    start_local = datetime.combine(local_day, datetime.min.time())
    return (
        local_to_utc_naive(start_local),
        local_to_utc_naive(start_local + timedelta(days=1)),
    )


def utc_aware(value: datetime) -> datetime:
    """把 naive UTC 标记为 UTC；aware 时间按自身偏移换算为 UTC。"""

    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso_utc(value: datetime) -> str:
    """对外输出带 UTC 偏移的 ISO 时间，避免 naive 字符串被误读。"""

    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.isoformat()


def new_uuid() -> str:
    """实体主键：UUID4 字符串。"""

    return str(uuid4())


class Base(DeclarativeBase):
    """所有实体的声明式基类。"""


class AuditMixin:
    """统一审计时间戳（同步与冲突裁决依赖 updated_at）。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
