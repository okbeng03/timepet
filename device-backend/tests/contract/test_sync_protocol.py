"""契约测试：设备端同步出站队列与退避/死信状态机（T015）。"""

import json

import httpx
import pytest
from sqlalchemy.orm import Session

from app.models.sync_queue import (
    STATE_DEAD,
    STATE_FAILED,
    STATE_PENDING,
    STATE_SENT,
    SyncQueueItem,
)
from app.services.sync_queue import SyncEngine


def _engine(handler) -> tuple[SyncEngine, httpx.AsyncClient]:  # type: ignore[no-untyped-def]
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return SyncEngine(base_url="http://admin.test", token="t", client=client), client


def test_enqueue_creates_pending_item(db_session: Session) -> None:
    SyncEngine.enqueue(db_session, "task", "task-1", {"name": "写作业"})

    items = db_session.query(SyncQueueItem).all()
    assert len(items) == 1
    assert items[0].state == STATE_PENDING
    assert items[0].attempts == 0
    assert json.loads(items[0].payload) == {"name": "写作业"}
    assert SyncEngine.pending_count(db_session) == 1


@pytest.mark.asyncio
async def test_push_marks_accepted_items_sent(db_session: Session) -> None:
    SyncEngine.enqueue(db_session, "task", "task-1", {"name": "写作业"})

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Device-Token"] == "t"
        return httpx.Response(200, json={"accepted": ["task-1"], "rejected": []})

    engine, client = _engine(handler)
    async with client:
        accepted, rejected = await engine.push_pending(db_session)

    assert (accepted, rejected) == (1, 0)
    item = db_session.query(SyncQueueItem).one()
    assert item.state == STATE_SENT
    assert SyncEngine.pending_count(db_session) == 0


@pytest.mark.asyncio
async def test_push_failure_backs_off_with_next_attempt(db_session: Session) -> None:
    SyncEngine.enqueue(db_session, "points_record", "p-1", {"delta": 10})

    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    engine, client = _engine(handler)
    async with client:
        accepted, rejected = await engine.push_pending(db_session)

    assert accepted == 0
    assert rejected == 1
    item = db_session.query(SyncQueueItem).one()
    assert item.state == STATE_FAILED
    assert item.attempts == 1
    assert item.next_attempt_at is not None


@pytest.mark.asyncio
async def test_rejected_item_is_retried_then_dead_letter(db_session: Session) -> None:
    SyncEngine.enqueue(db_session, "task", "task-9", {"name": "背书"})

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"accepted": [], "rejected": [{"entity_id": "task-9", "reason": "invalid"}]}
        )

    engine, client = _engine(handler)
    async with client:
        for _ in range(20):
            await engine.push_pending(db_session)
            item = db_session.query(SyncQueueItem).one()
            if item.state == STATE_DEAD:
                break
            # 手动清除退避等待，模拟时间推进
            item.next_attempt_at = None
            db_session.commit()

    item = db_session.query(SyncQueueItem).one()
    assert item.state == STATE_DEAD
    assert item.attempts >= 20


@pytest.mark.asyncio
async def test_pull_returns_none_on_304() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(304)

    engine, client = _engine(handler)
    async with client:
        assert await engine.pull(3) is None


@pytest.mark.asyncio
async def test_pull_returns_payload_on_200() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["since_version"] == "0"
        return httpx.Response(200, json={"version": 5, "users": []})

    engine, client = _engine(handler)
    async with client:
        payload = await engine.pull(0)

    assert payload == {"version": 5, "users": []}
