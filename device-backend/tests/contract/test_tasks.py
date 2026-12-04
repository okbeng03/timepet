"""契约测试：任务端点（T057，contracts/device-api.md）。"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.users import create_user


def _user(db_session: Session) -> str:
    return create_user(db_session, name="小美", wake_word="小卡小卡").id


def test_create_task_returns_confirmation_text(client: TestClient, db_session: Session) -> None:
    user_id = _user(db_session)

    response = client.post(
        "/api/tasks",
        json={
            "user_id": user_id,
            "name": "写作业",
            "duration_minutes": 30,
            "start_at": "2026-11-09T16:00:00",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["id"]
    assert data["status"] == "pending"
    assert data["points_value"] == 30
    assert "写作业" in data["confirm_text"]


def test_confirm_start_returns_countdown(client: TestClient, db_session: Session) -> None:
    user_id = _user(db_session)
    task_id = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "背书", "duration_minutes": 15, "start_at": None},
    ).json()["data"]["id"]

    data = client.post(f"/api/tasks/{task_id}/confirm-start").json()["data"]

    assert data["countdown_id"]
    assert data["ends_at"]


def test_complete_returns_points_and_makeup_flag(
    client: TestClient, db_session: Session
) -> None:
    user_id = _user(db_session)
    task_id = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "练琴", "duration_minutes": 20, "start_at": None},
    ).json()["data"]["id"]
    client.post(f"/api/tasks/{task_id}/confirm-start")
    from app.models.task import STATUS_TIME_ENDED, transition_task
    from app.services.tasks import get_task

    transition_task(get_task(db_session, task_id), STATUS_TIME_ENDED)
    db_session.commit()

    data = client.post(f"/api/tasks/{task_id}/complete").json()["data"]

    assert data["points_awarded"] == 20
    assert data["is_makeup"] is False


def test_time_ended_complete_returns_makeup_flag(
    client: TestClient, db_session: Session
) -> None:
    user_id = _user(db_session)
    task_id = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "背书", "duration_minutes": 20, "start_at": None},
    ).json()["data"]["id"]
    client.post(f"/api/tasks/{task_id}/confirm-start")
    from app.services.tasks import finish_task_time, get_task

    finish_task_time(db_session, get_task(db_session, task_id))

    data = client.post(f"/api/tasks/{task_id}/complete").json()["data"]

    assert data["points_awarded"] == 20 - 12
    assert data["is_makeup"] is True


def test_early_complete_returns_points_and_clears_countdown(
    client: TestClient, db_session: Session
) -> None:
    user_id = _user(db_session)
    task_id = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "画画", "duration_minutes": 15, "start_at": None},
    ).json()["data"]["id"]
    client.post(f"/api/tasks/{task_id}/confirm-start")
    assert (
        client.get(f"/api/status-summary?user_id={user_id}").json()["data"]["countdown"]
        is not None
    )

    data = client.post(f"/api/tasks/{task_id}/complete").json()["data"]

    assert data["points_awarded"] == 15
    assert data["is_makeup"] is False
    assert (
        client.get(f"/api/status-summary?user_id={user_id}").json()["data"]["countdown"]
        is None
    )
    points = client.get(f"/api/points?user_id={user_id}").json()["data"]
    assert points["recent_records"][0]["reason"] == "task_early_complete"


def test_cancel_publishes_countdown_cancelled(client: TestClient, db_session: Session) -> None:
    user_id = _user(db_session)
    task_id = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "跳绳", "duration_minutes": 10, "start_at": None},
    ).json()["data"]["id"]
    client.post(f"/api/tasks/{task_id}/confirm-start")
    assert client.portal is not None

    with client.websocket_connect("/ws") as websocket:
        response = client.post(f"/api/tasks/{task_id}/cancel", json={})
        assert response.status_code == 200
        event = None
        for _ in range(8):
            candidate = websocket.receive_json()
            if (
                candidate["type"] == "countdown"
                and candidate["payload"].get("status") == "cancelled"
            ):
                event = candidate
                break

    assert event is not None
    assert event["payload"]["user_id"] == user_id
    assert event["payload"]["remaining_seconds"] == 0
    assert (
        client.get(f"/api/status-summary?user_id={user_id}").json()["data"]["countdown"]
        is None
    )


def test_reschedule_and_extend_return_new_task(
    client: TestClient, db_session: Session
) -> None:
    user_id = _user(db_session)
    task_id = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "写作业", "duration_minutes": 30, "start_at": None},
    ).json()["data"]["id"]
    client.post(f"/api/tasks/{task_id}/confirm-start")
    from app.models.task import STATUS_TIME_ENDED, transition_task
    from app.services.tasks import get_task

    transition_task(get_task(db_session, task_id), STATUS_TIME_ENDED)
    db_session.commit()

    extended = client.post(
        f"/api/tasks/{task_id}/extend", json={"added_minutes": 10}
    ).json()["data"]
    assert extended["parent_task_id"] == task_id
    assert extended["duration_minutes"] == 10
    assert extended["points_value"] == 10

    other_id = client.post(
        "/api/tasks",
        json={
            "user_id": user_id,
            "name": "画画",
            "duration_minutes": 30,
            "start_at": "2026-11-10T16:00:00",
        },
    ).json()["data"]["id"]
    db_session.commit()
    from app.models.task import STATUS_REMINDER_UNCONFIRMED, transition_task
    from app.services.tasks import get_task

    target = get_task(db_session, other_id)
    assert target is not None
    transition_task(target, STATUS_REMINDER_UNCONFIRMED)

    rescheduled = client.post(
        f"/api/tasks/{other_id}/reschedule", json={"new_start_at": "2026-11-11T16:00:00"}
    ).json()["data"]
    assert rescheduled["parent_task_id"] == other_id


def test_task_not_found_uses_child_friendly_message(
    client: TestClient, db_session: Session
) -> None:
    _user(db_session)

    response = client.post("/api/tasks/not-exist/confirm-start")

    assert response.status_code == 404
    assert response.json()["msg"]


def test_invalid_duration_rejected(client: TestClient, db_session: Session) -> None:
    user_id = _user(db_session)

    response = client.post(
        "/api/tasks",
        json={"user_id": user_id, "name": "写作业", "duration_minutes": 0, "start_at": None},
    )

    assert response.status_code == 422
    assert response.json()["code"] == 4220
