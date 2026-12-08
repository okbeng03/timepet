"""管理端测试夹具：内存库、API 客户端、JWT 辅助。"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.seed import seed_admin
from app.core.seed_safety_cases import seed_safety_cases
from app.models import (  # noqa: F401  注册 metadata
    admin_data,
    admin_user,
    audit,
    sync_inbox,
    version,
)
from app.models.base import Base
from app.models.db import get_db
from app.security.auth import create_access_token
from timepet_core import events  # noqa: F401
from timepet_device_domain import (  # noqa: F401  注册共享领域表到 metadata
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


@pytest.fixture()
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with testing_session() as session:
        seed_admin(session)
        seed_safety_cases(session)
        yield session
    engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Iterator[TestClient]:
    from app.main import app

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    token = create_access_token("parent", "parent")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def super_admin_headers() -> dict[str, str]:
    token = create_access_token("root", "admin")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def device_headers() -> dict[str, str]:
    from app.core.config import settings

    return {"X-Device-Token": settings.device_token}
