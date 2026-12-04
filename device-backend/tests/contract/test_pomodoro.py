"""契约测试：番茄钟端点（T057）。"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.users import create_user


def test_start_and_stop_pomodoro(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id

    started = client.post(
        "/api/pomodoro/start",
        json={"user_id": user_id, "focus_minutes": 25, "break_minutes": 5},
    )
    assert started.status_code == 200
    payload = started.json()["data"]
    assert payload["session_id"]
    assert payload["phase"] == "focus"
    assert payload["ends_at"]

    stopped = client.post(f"/api/pomodoro/{payload['session_id']}/stop")
    assert stopped.status_code == 200
    assert stopped.json()["data"]["rounds_completed"] == 0


def test_pomodoro_not_found(client: TestClient) -> None:
    response = client.post("/api/pomodoro/not-exist/stop")

    assert response.status_code == 404
    assert response.json()["msg"]


def test_pomodoro_duration_bounds(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id

    response = client.post(
        "/api/pomodoro/start", json={"user_id": user_id, "focus_minutes": 200}
    )

    assert response.status_code == 422
