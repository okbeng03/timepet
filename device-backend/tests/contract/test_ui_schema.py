"""契约测试：GET /api/ui-schema、status-summary 与配置变更 WS（T104）。"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.realtime import publish_ui_mode
from app.services.ui_config import notify_schema_changed, notify_theme_changed
from app.services.users import create_user


def test_get_ui_schema_contract(client: TestClient, db_session: Session) -> None:
    body = client.get("/api/ui-schema").json()

    assert body["code"] == 0
    data = body["data"]
    assert data["version"] >= 1
    assert len(data["schema"]["layouts"]) == 4
    assert data["schema"]["viewport"]["width"] == 800
    assert data["theme"]["name"]
    assert data["theme"]["tokens"]["colors"]["primary"]
    names = {item["name"] for item in data["components"]}
    assert {"date", "status", "time", "countdown", "pet", "voice"} <= names


def test_status_summary_contract(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, name="小满", wake_word="满满满")

    body = client.get("/api/status-summary", params={"user_id": user.id}).json()

    assert body["code"] == 0
    assert body["data"]["user_id"] == user.id
    assert body["data"]["has_alarm"] is False
    assert body["data"]["pending_task_count"] == 0


def test_config_change_ws_events(client: TestClient) -> None:
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(notify_schema_changed, 3)
        schema_event = websocket.receive_json()
        client.portal.call(notify_theme_changed, 2)
        theme_event = websocket.receive_json()

    assert schema_event["type"] == "schema_changed"
    assert schema_event["payload"] == {"version": 3}
    assert theme_event["type"] == "theme_changed"
    assert theme_event["payload"] == {"version": 2}


def test_ui_mode_ws_event(client: TestClient, db_session: Session) -> None:
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(publish_ui_mode, db_session)
        event = websocket.receive_json()

    assert event["type"] == "ui_mode"
    assert event["payload"]["mode"] in {"normal", "focus"}
    assert event["payload"]["layout"] in {"single", "dual"}
    assert event["payload"]["transition"]["duration"] > 0
