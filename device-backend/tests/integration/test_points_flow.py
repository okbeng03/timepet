"""积分成长闭环（T097）：完成 → 到账 → happy → 升级 → 派生 schema；双用户隔离。"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.seed import default_definition
from app.models.base import utcnow
from app.models.points import PointsRule
from app.models.task import STATUS_IN_PROGRESS, Task
from app.models.ui import ORIGIN_ADMIN, UiSchema
from app.services.points import points_for_duration
from app.services.sync_queue import SyncEngine
from app.services.ui_schema import derive
from app.services.users import create_user
from app.ws.hub import hub


@pytest.fixture()
def captured_events(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    async def capture(
        event_type: str, payload: dict[str, Any], user_id: str | None = None
    ) -> None:
        events.append(
            {"type": event_type, "payload": dict(payload), "user_id": user_id}
        )

    monkeypatch.setattr(hub, "broadcast", capture)
    return events


def test_completion_triggers_points_happy_and_upgrade(
    client: TestClient, db_session: Session, captured_events: list[dict[str, Any]]
) -> None:
    derive.reset_registry()
    first = create_user(db_session, name="小满", wake_word="满满满")
    second = create_user(db_session, name="小星", wake_word="星星星")
    if db_session.scalar(select(UiSchema).where(UiSchema.version == 1)) is None:
        db_session.add(
            UiSchema(
                version=1,
                name="default",
                definition=default_definition(),
                origin=ORIGIN_ADMIN,
                active=True,
            )
        )
    db_session.add(PointsRule(duration_minutes=1, points=60, streak_bonus=0))
    db_session.commit()

    task = Task(
        user_id=first.id,
        name="写作业",
        duration_minutes=1,
        start_at=utcnow(),
        points_value=points_for_duration(1, db=db_session),
        status=STATUS_IN_PROGRESS,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    body = client.post(f"/api/tasks/{task.id}/complete").json()
    assert body["code"] == 0

    points_events = [
        event
        for event in captured_events
        if event["type"] == "points" and event["user_id"] == first.id
    ]
    assert points_events
    assert points_events[0]["payload"]["leveled_up"] is True
    assert points_events[0]["payload"]["level"] == 2

    happy_events = [
        event
        for event in captured_events
        if event["type"] == "pet_state"
        and event["user_id"] == first.id
        and event["payload"].get("state") == "happy"
    ]
    assert happy_events

    schema_events = [
        event for event in captured_events if event["type"] == "schema_changed"
    ]
    assert schema_events
    assert schema_events[0]["payload"]["version"] > 1
    assert schema_events[0]["user_id"] == first.id

    derived = derive.active_schema()
    assert derived.origin == "device_upgrade"
    assert derived.parent_version == 1
    assert derived.pet_component == "pet-l2"
    assert derive.pet_instance_ids(derived.definition, "user2") == derive.BASE_PET_IDS["user2"]
    assert SyncEngine.pending_count(db_session) >= 1

    first_summary = client.get("/api/points", params={"user_id": first.id}).json()["data"]
    second_summary = client.get("/api/points", params={"user_id": second.id}).json()["data"]
    assert first_summary["points_total"] == 60
    assert first_summary["level"] == 2
    assert second_summary["points_total"] == 0
    assert second_summary["level"] == 1
    assert not [
        event
        for event in captured_events
        if event["type"] == "points" and event["user_id"] == second.id
    ]
