"""契约测试：闹钟端点（T057）。"""

from datetime import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.alarm import REPEAT_DAILY, REPEAT_ONCE
from app.services import alarms as alarm_service
from app.services.users import create_user


def test_alarm_crud(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id

    created = client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": "daily"},
    )
    assert created.status_code == 200
    alarm = created.json()["data"]
    assert alarm["id"]
    assert alarm["repeat_rule"] == "daily"
    assert alarm["enabled"] is True
    assert alarm["next_trigger_at"]

    listed = client.get(f"/api/alarms?user_id={user_id}").json()["data"]
    assert len(listed) == 1

    deleted = client.delete(f"/api/alarms/{alarm['id']}")
    assert deleted.status_code == 200
    assert client.get(f"/api/alarms?user_id={user_id}").json()["data"] == []


def test_alarm_create_publishes_status_summary(
    client: TestClient, db_session: Session
) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id
    assert client.portal is not None

    with client.websocket_connect("/ws") as websocket:
        created = client.post(
            "/api/alarms",
            json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": REPEAT_ONCE},
        )
        assert created.status_code == 200
        event = websocket.receive_json()

    assert event["type"] == "status_summary"
    assert event["payload"].get("user_id") == user_id, event
    assert event["payload"]["has_alarm"] is True
    assert event["payload"]["pending_task_count"] == 0


def test_duplicate_alarm_rejected(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id
    payload = {"user_id": user_id, "trigger_time": "07:00", "repeat_rule": REPEAT_DAILY}

    assert client.post("/api/alarms", json=payload).status_code == 200
    duplicate = client.post("/api/alarms", json=payload)

    assert duplicate.status_code == 422
    assert "已经设过" in duplicate.json()["msg"]
    assert len(client.get(f"/api/alarms?user_id={user_id}").json()["data"]) == 1


def test_non_duplicate_alarms_allowed(client: TestClient, db_session: Session) -> None:
    first = create_user(db_session, name="小美", wake_word="小卡小卡")
    second = create_user(db_session, name="小刚", wake_word="皮皮鲁")
    user_id = first.id

    assert client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": REPEAT_DAILY},
    ).status_code == 200
    assert client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": REPEAT_ONCE},
    ).status_code == 200
    assert client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:30", "repeat_rule": REPEAT_DAILY},
    ).status_code == 200
    assert client.post(
        "/api/alarms",
        json={"user_id": second.id, "trigger_time": "07:00", "repeat_rule": REPEAT_DAILY},
    ).status_code == 200


def test_disabled_alarm_does_not_block_new_one(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id
    alarm = alarm_service.create_alarm(
        db_session, user_id=user_id, trigger_time=time(7, 0), repeat_rule=REPEAT_ONCE
    )
    alarm.enabled = False
    db_session.commit()

    response = client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": REPEAT_ONCE},
    )

    assert response.status_code == 200


def test_invalid_repeat_rule_rejected(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id

    response = client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": "yearly"},
    )

    assert response.status_code == 422


def test_snooze_endpoint(client: TestClient, db_session: Session) -> None:
    user_id = create_user(db_session, name="小美", wake_word="小卡小卡").id
    alarm_id = client.post(
        "/api/alarms",
        json={"user_id": user_id, "trigger_time": "07:00", "repeat_rule": "once"},
    ).json()["data"]["id"]

    response = client.post(f"/api/alarms/{alarm_id}/snooze", json={"minutes": 5})

    assert response.status_code == 200
    assert response.json()["data"]["enabled"] is True
