"""统一 SQLAlchemy 基类、审计字段与 SQLite 连接配置。"""

from datetime import UTC, datetime, timedelta, tzinfo
from uuid import uuid4

from sqlalchemy import DateTime, Integer, String, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool

from .context import current_actor


def utcnow() -> datetime:
    """naive UTC；SQLite/MySQL 均保持同一口径。"""

    return datetime.now(UTC).replace(tzinfo=None)


def localnow() -> datetime:
    return datetime.now().astimezone()


def _local_tz() -> tzinfo:
    tz = datetime.now().astimezone().tzinfo
    assert tz is not None
    return tz


def local_to_utc_naive(value: datetime) -> datetime:
    aware = value if value.tzinfo is not None else value.replace(tzinfo=_local_tz())
    return aware.astimezone(UTC).replace(tzinfo=None)


def utc_naive_to_local(value: datetime) -> datetime:
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.astimezone(_local_tz()).replace(tzinfo=None)


def normalize_datetime(value: datetime) -> datetime:
    return local_to_utc_naive(value)


def local_day_bounds_utc(value: datetime) -> tuple[datetime, datetime]:
    local_day = utc_naive_to_local(value).date()
    start_local = datetime.combine(local_day, datetime.min.time())
    return (
        local_to_utc_naive(start_local),
        local_to_utc_naive(start_local + timedelta(days=1)),
    )


def utc_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def iso_utc(value: datetime) -> str:
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.isoformat()


def new_uuid() -> str:
    return str(uuid4())


class Base(DeclarativeBase):
    """所有实体的唯一声明式基类。"""


class AuditMixin:
    """统一审计字段；由 SQLAlchemy 事件自动填充操作者与版本。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    created_by: Mapped[str] = mapped_column(
        String(64), default=lambda: current_actor(), nullable=False
    )
    modified_by: Mapped[str] = mapped_column(
        String(64),
        default=lambda: current_actor(),
        onupdate=lambda: current_actor(),
        nullable=False,
    )
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    deleted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


@event.listens_for(Base, "before_insert", propagate=True)
def _fill_created(_mapper: object, _connection: object, target: object) -> None:
    actor = current_actor()
    if getattr(target, "created_by", None) in (None, ""):
        target.created_by = actor  # type: ignore[attr-defined]
    if getattr(target, "modified_by", None) in (None, ""):
        target.modified_by = actor  # type: ignore[attr-defined]
    if getattr(target, "row_version", None) in (None, 0):
        target.row_version = 1  # type: ignore[attr-defined]


@event.listens_for(Base, "before_update", propagate=True)
def _fill_modified(_mapper: object, _connection: object, target: object) -> None:
    actor = current_actor()
    if hasattr(target, "modified_by"):
        target.modified_by = actor
    if hasattr(target, "row_version"):
        target.row_version = int(target.row_version or 1) + 1


def build_engine(url: str) -> Engine:
    """SQLite 启用 WAL/超时；其他数据库保持默认。"""

    kwargs: dict[str, object] = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool

    engine = create_engine(url, **kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection: object, _record: object) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

    return engine
