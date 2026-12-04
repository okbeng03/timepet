"""契约测试：GET /api/points、WS `points`、complete 返回（T096）。"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.task import STATUS_IN_PROGRESS, Task
from app.services.realtime import publish
from app.services.users import create_user


def test_get_points_envelope(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, name="小满", wake_word="满满满")

    body = client.get("/api/points", params={"user_id": user.id}).json()

    assert body["code"] == 0
    assert body["data"]["points_total"] == 0
    assert body["data"]["level"] == 1
    assert body["data"]["recent_records"] == []


def test_ws_points_event_shape(client: TestClient) -> None:
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(
            publish,
            "points",
            {
                "delta": 12,
                "balance_after": 42,
                "level": 2,
                "reason": "task_full",
                "task_id": "task-1",
            },
            "user-1",
        )
        event = websocket.receive_json()

    assert event["type"] == "points"
    assert event["payload"]["user_id"] == "user-1"
    assert event["payload"]["balance_after"] == 42
    assert event["payload"]["level"] == 2


def test_complete_returns_points_and_creates_record(
    client: TestClient, db_session: Session
) -> None:
    user = create_user(db_session, name="小满", wake_word="满满满")
    task = Task(
        user_id=user.id,
        name="写作业",
        duration_minutes=15,
        start_at=utcnow(),
        points_value=15,
        status=STATUS_IN_PROGRESS,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    body = client.post(f"/api/tasks/{task.id}/complete").json()

    assert body["code"] == 0
    assert body["data"]["points_awarded"] == 15
    records = client.get("/api/points", params={"user_id": user.id}).json()["data"]
    assert records["points_total"] == 15
    assert records["recent_records"][0]["reason"] in {"task_full", "task_early_complete"}
