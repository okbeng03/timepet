"""契约测试：浏览器识别文本调试端点（默认关闭）。"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.users import create_user


def test_debug_asr_disabled_by_default(client: TestClient) -> None:
    response = client.post("/api/debug/asr", json={"text": "小卡小卡，你好"})

    assert response.status_code == 403
    assert response.json()["msg"]


def test_debug_asr_runs_wake_flow(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "debug_browser_mic", True)
    user = create_user(db_session, name="小美", wake_word="小卡小卡")

    with client.websocket_connect("/ws") as websocket:
        response = client.post("/api/debug/asr", json={"text": "小卡小卡，你好"})
        event = websocket.receive_json()

    data = response.json()["data"]
    assert data["status"] == "success"
    assert data["user_id"] == user.id
    assert event["type"] == "pet_state"
    assert event["payload"]["state"] == "listening"


def test_debug_asr_rejects_non_wake_text(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "debug_browser_mic", True)
    create_user(db_session, name="小美", wake_word="小卡小卡")

    response = client.post("/api/debug/asr", json={"text": "今天天气不错"})

    assert response.json()["data"]["status"] == "no_match"
    assert response.json()["data"]["user_id"] is None


def test_debug_asr_requires_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "debug_browser_mic", True)

    response = client.post("/api/debug/asr", json={})

    assert response.status_code == 422
