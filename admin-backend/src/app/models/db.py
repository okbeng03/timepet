"""管理库 engine / session / 建表引导。"""

from collections.abc import Iterator

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from timepet_core.database import Base, build_engine

engine = build_engine(settings.db_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def init_db() -> None:
    from app.models import admin_data, admin_user, audit, sync_inbox, version  # noqa: F401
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
