"""设备端测试夹具：内存库、API 客户端、可控时钟与假 Provider。"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (  # noqa: F401  确保模型注册到 metadata
    alarm,
    conversation,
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
from app.models.base import Base, utcnow
from app.models.db import get_db


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试不受本地 .env 影响，调试开关默认关闭。"""

    from app.core.config import settings

    monkeypatch.setattr(settings, "debug_browser_mic", False)
    monkeypatch.setattr(settings, "voice_enabled", False)


@pytest.fixture(autouse=True)
def _fixed_local_timezone(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试按 UTC 作为设备本地时区，避免机器时区影响断言。"""

    from timepet_core import database as core_db

    monkeypatch.setattr(core_db, "_local_tz", lambda: UTC)


@pytest.fixture(autouse=True)
def _reset_schema_versions() -> Iterator[None]:
    """升级派生的 schema 版本链逐用例重置。"""

    from app.services.ui_schema import derive

    derive.reset_registry()
    yield
    derive.reset_registry()


@pytest.fixture(autouse=True)
def _reset_provider_overrides() -> Iterator[None]:
    """云端 Provider 替身逐用例清理，避免跨测试串味。"""

    from app.harness import providers

    providers.set_llm_override(None)
    providers.set_search_override(None)
    yield
    providers.set_llm_override(None)
    providers.set_search_override(None)


@pytest.fixture(autouse=True)
def _reset_runtime_state() -> Iterator[None]:
    """运行时状态为进程内单例，逐用例重置避免串味。"""

    from app.services.runtime_state import runtime_state

    runtime_state.reset()
    yield
    runtime_state.reset()


@pytest.fixture()
def db_session() -> Iterator[Session]:
    """每个用例独立的内存 SQLite。"""

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with testing_session() as session:
        yield session
    engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Iterator[TestClient]:
    """覆盖 get_db 的 TestClient（不走真实数据库）。"""

    from app.main import app

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


class FakeClock:
    """可控时钟：测试中推进时间而不 sleep。"""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 11, 6, 9, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> datetime:
        from datetime import timedelta

        self._now = self._now + timedelta(seconds=seconds)
        return self._now


class FakeLLMProvider:
    """LLM Provider 替身：按预设脚本返回，不触网。"""

    def __init__(self, responses: list[str] | None = None) -> None:
        self.responses = responses or ["好的，我们一起来安排吧。"]
        self.calls: list[dict[str, Any]] = []

    async def complete(self, prompt: str, **kwargs: Any) -> str:
        self.calls.append({"prompt": prompt, **kwargs})
        if not self.responses:
            return ""
        return self.responses.pop(0)


@pytest.fixture()
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture()
def fake_llm() -> FakeLLMProvider:
    return FakeLLMProvider()


@pytest.fixture()
def now_utc() -> datetime:
    return utcnow()
