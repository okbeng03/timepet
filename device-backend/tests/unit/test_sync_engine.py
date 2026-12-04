"""SyncEngine 分支补口（T140）：空队列、拒绝、失败退避、死信与拉取异常。"""

import asyncio

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.sync_queue import STATE_DEAD, STATE_FAILED, STATE_SENT
from app.services.sync_queue import SyncEngine


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_push_empty_queue_is_noop(db_session: Session) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("不应发起请求")

    engine = SyncEngine(client=_client(handler))
    assert asyncio.run(engine.push_pending(db_session)) == (0, 0)


def test_push_accepts_rejects_and_marks_dead(db_session: Session) -> None:
    accepted = SyncEngine.enqueue(db_session, "user_points", "u-1", {"balance": 1})
    rejected = SyncEngine.enqueue(db_session, "wake_attempt", "w-1", {"outcome": "no_match"})
    missing = SyncEngine.enqueue(db_session, "usage_usage", "u-3", {"count": 2})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "accepted": [accepted.entity_id],
                "rejected": [{"entity_id": rejected.entity_id, "reason": "invalid"}],
            },
        )

    asyncio.run(SyncEngine(client=_client(handler)).push_pending(db_session))
    db_session.refresh(accepted)
    db_session.refresh(rejected)
    db_session.refresh(missing)
    assert accepted.state == STATE_SENT
    assert rejected.state == STATE_FAILED and rejected.last_error == "invalid"
    assert missing.last_error == "missing in response"

    rejected.next_attempt_at = None
    db_session.commit()
    settings.sync_max_attempts = 1
    try:
        asyncio.run(SyncEngine(client=_client(handler)).push_pending(db_session))
        db_session.refresh(rejected)
        assert rejected.state == STATE_DEAD
    finally:
        settings.sync_max_attempts = 3


def test_push_http_failure_marks_failed(db_session: Session) -> None:
    item = SyncEngine.enqueue(db_session, "llm_record", "r-1", {"capability": "chat"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"msg": "busy"})

    result = asyncio.run(SyncEngine(client=_client(handler)).push_pending(db_session))
    db_session.refresh(item)
    assert result == (0, 1)
    assert item.state == STATE_FAILED and "503" in str(item.last_error)


def test_push_network_error_marks_failed(db_session: Session) -> None:
    item = SyncEngine.enqueue(db_session, "user_points", "u-2", {"balance": 3})

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    result = asyncio.run(SyncEngine(client=_client(handler)).push_pending(db_session))
    db_session.refresh(item)
    assert result == (0, 1)
    assert item.state == STATE_FAILED and "network" in str(item.last_error)


def test_pull_branches(db_session: Session) -> None:
    responses = [
        httpx.Response(304),
        httpx.Response(500),
        httpx.Response(200, json={"version": 3}),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return responses.pop(0)

    engine = SyncEngine(client=_client(handler))
    assert asyncio.run(engine.pull(1)) is None
    assert asyncio.run(engine.pull(2)) is None
    assert asyncio.run(engine.pull(3)) == {"version": 3}


def test_pull_network_error_returns_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    engine = SyncEngine(client=_client(handler))
    assert asyncio.run(engine.pull(0)) is None
