"""管理库 engine / session / 建表引导。"""

from collections.abc import Iterator
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.base import Base


def build_engine(url: str) -> Engine:
    kwargs: dict[str, Any] = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


engine = build_engine(settings.db_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def _migrate_sqlite_schema() -> None:
    """补齐旧库缺失的列；create_all 不会升级已存在的表。"""
    if not settings.db_url.startswith("sqlite"):
        return
    with engine.begin() as connection:
        columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(admin_components)"))
        }
        if columns and "version" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE admin_components "
                    "ADD COLUMN version VARCHAR(32) DEFAULT '1' NOT NULL"
                )
            )


def init_db() -> None:
    from app.models import admin_data, admin_user, sync_inbox, version  # noqa: F401

    Base.metadata.create_all(engine)
    _migrate_sqlite_schema()
