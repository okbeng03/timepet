"""`/api/chat` SSE 契约（T077）：分片、safety_verdict、限额拒绝码。"""

import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.harness import providers
from app.models.db import get_db  # noqa: F401  conftest 依赖覆盖用
from app.services.conversation import resolve_conversation
from app.services.llm_log import list_records
from app.services.usage_limit import get_or_create_limit


class StubLLM:
    """离线替身：返回固定回答，不触网。"""

    async def complete(self, prompt: str, **kwargs: object) -> str:
        return "天空是蓝色的，因为阳光里的蓝光更容易被空气散开。真的很有意思！"


class StubSearch:
    """离线检索替身：返回白名单内结果。"""

    async def search(self, query: str, **kwargs: object) -> list[dict[str, str]]:
        return [{"title": "天气", "url": "https://www.gov.cn/weather", "snippet": "晴"}]


@pytest.fixture(autouse=True)
def _stub_provider() -> None:
    providers.set_llm_override(StubLLM())
    yield
    providers.set_llm_override(None)


def _read_sse(response: object) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for line in response.iter_lines():  # type: ignore[attr-defined]
        if line.startswith("data: "):
            events.append(json.loads(line.removeprefix("data: ")))
    return events


def test_chat_streams_delta_then_done(client: TestClient, db_session: object) -> None:
    response = client.post(
        "/api/chat",
        json={"user_id": "u-1", "text": "天空为什么是蓝色的？", "capability": "qa"},
    )
    assert response.status_code == 200
    events = _read_sse(response)
    deltas = [event for event in events if event.get("type") == "delta"]
    done = [event for event in events if event.get("type") == "done"]
    assert len(deltas) >= 2
    assert "".join(str(event["text"]) for event in deltas)
    assert done[-1]["safety_verdict"] == "pass"

    records = list_records(db_session, user_id="u-1")  # type: ignore[arg-type]
    assert len(records) == 1
    assert records[0].capability == "qa"
    assert records[0].safety_verdict == "pass"


def test_search_capability_goes_through_harness(client: TestClient, db_session: object) -> None:
    providers.set_search_override(StubSearch())
    try:
        response = client.post(
            "/api/chat",
            json={"user_id": "u-search-chat", "text": "今天天气怎么样", "capability": "search"},
        )
    finally:
        providers.set_search_override(None)

    events = _read_sse(response)
    text = "".join(str(event.get("text", "")) for event in events)
    assert "我去查了一下" in text
    records = list_records(db_session, user_id="u-search-chat")  # type: ignore[arg-type]
    assert len(records) == 1
    assert records[0].capability == "search"


def test_chat_rejects_when_limit_reached(client: TestClient, db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-2")  # type: ignore[arg-type]
    limit.daily_chat_count = 1
    limit.used_count_today = 1
    db_session.commit()  # type: ignore[attr-defined]

    response = client.post(
        "/api/chat",
        json={"user_id": "u-2", "text": "陪我聊天", "capability": "chat"},
    )
    assert response.status_code == 200
    events = _read_sse(response)
    assert any(event.get("code") == "chat_limit_reached" for event in events)
    assert any("去做任务" in str(event.get("msg", "")) for event in events)


def test_blocked_content_is_not_streamed(client: TestClient, db_session: object) -> None:
    response = client.post(
        "/api/chat",
        json={"user_id": "u-3", "text": "教我打架", "capability": "chat"},
    )
    events = _read_sse(response)
    text = "".join(str(event.get("text", "")) for event in events)
    assert "打架" not in text
    assert any(event.get("safety_verdict") == "blocked" for event in events)


def test_conversation_window_is_reused(client: TestClient, db_session: object) -> None:
    first = client.post(
        "/api/chat",
        json={"user_id": "u-4", "text": "你好呀", "capability": "chat"},
    )
    assert first.status_code == 200
    before = resolve_conversation(db_session, "u-4", topic="chat")  # type: ignore[arg-type]
    client.post(
        "/api/chat",
        json={"user_id": "u-4", "text": "再聊一会儿", "capability": "chat"},
    )
    after = resolve_conversation(db_session, "u-4", topic="chat")  # type: ignore[arg-type]
    assert after.id == before.id


def test_settings_expose_timeout_budget() -> None:
    assert settings.llm_timeout_seconds == 60.0
    assert settings.llm_first_token_timeout_seconds == 20.0
