"""设备库 engine / session / 建表引导。"""

from collections.abc import Iterator
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.base import Base


def build_engine(url: str) -> Engine:
    """按 URL 构建 engine；SQLite 需要关闭线程检查，内存库需共享连接池。"""

    kwargs: dict[str, Any] = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


engine = build_engine(settings.db_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：请求级 session。"""

    with SessionLocal() as session:
        yield session


def _migrate_sqlite_schema() -> None:
    """补齐旧库缺失的列；create_all 不会升级已存在的表。"""
    if not settings.db_url.startswith("sqlite"):
        return
    with engine.begin() as connection:
        user_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(users)"))}
        if user_columns and "active" not in user_columns:
            connection.execute(
                text("ALTER TABLE users ADD COLUMN active BOOLEAN DEFAULT 1 NOT NULL")
            )

        task_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(tasks)"))}
        if task_columns and "execution_mode" not in task_columns:
            connection.execute(
                text(
                    "ALTER TABLE tasks ADD COLUMN execution_mode "
                    "VARCHAR(16) DEFAULT 'standard' NOT NULL"
                )
            )

        llm_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(llm_records)"))}
        if llm_columns and "first_token_ms" not in llm_columns:
            connection.execute(
                text(
                    "ALTER TABLE llm_records ADD COLUMN first_token_ms "
                    "INTEGER DEFAULT 0 NOT NULL"
                )
            )


def init_db() -> None:
    """启动引导：导入全部模型后建表（原型阶段不引入迁移工具）。"""

    from app.models import (  # noqa: F401
        alarm,
        conversation,
        conversation_turn,
        countdown,
        llm_record,
        memory,
        points,
        pomodoro,
        provider,
        sync_queue,
        task,
        ui,
        usage_limit,
        user,
        wake_attempt,
    )

    Base.metadata.create_all(engine)
    _migrate_sqlite_schema()
