"""设备库 engine / session / 建表引导。"""

from collections.abc import Iterator

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from timepet_core.database import Base
from timepet_core.database import build_engine as _build_engine


def build_engine(url: str) -> Engine:
    """统一走共享 SQLite 配置（WAL / busy_timeout）。"""

    return _build_engine(url)


engine = build_engine(settings.db_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：请求级 session。"""

    with SessionLocal() as session:
        yield session


def init_db() -> None:
    """启动引导：导入全部模型后建表（原型阶段不引入迁移工具）。"""

    from timepet_core import events  # noqa: F401
    from timepet_device_domain import (  # noqa: F401
        alarm,
        conversation,
        conversation_turn,
        countdown,
        llm_record,
        memory,
        points,
        pomodoro,
        provider,
        task,
        ui,
        usage_limit,
        user,
        wake_attempt,
    )

    Base.metadata.create_all(engine)
