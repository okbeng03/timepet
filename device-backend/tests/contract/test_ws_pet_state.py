"""契约测试：WS `pet_state` / `voice_text` / 浏览器播报事件信封（T042）。"""

import pytest
from fastapi.testclient import TestClient

from app.services.pet_state import pet_state_service
from app.tts.piper_engine import RemotePlayer


def test_pet_state_event_shape(client: TestClient) -> None:
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(
            pet_state_service.transition, "user-1", "listening", {"reason": "wake_word"}
        )
        event = websocket.receive_json()

    assert event["type"] == "pet_state"
    assert event["payload"] == {
        "user_id": "user-1",
        "state": "listening",
        "context": {"reason": "wake_word"},
    }


def test_voice_text_event_shape(client: TestClient) -> None:
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(
            pet_state_service.broadcast_voice, "user-1", "speaking", "你好呀"
        )
        event = websocket.receive_json()

    assert event["type"] == "voice_text"
    assert event["payload"] == {
        "user_id": "user-1",
        "phase": "speaking",
        "text": "你好呀",
    }


def test_voice_speak_event_shape(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pet_state_service, "tts", RemotePlayer())
    monkeypatch.setattr(pet_state_service, "prompt_tts", RemotePlayer(prompt=True))
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(
            pet_state_service.broadcast_voice, "user-2", "speaking", "该喝水啦"
        )
        websocket.receive_json()  # voice_text
        event = websocket.receive_json()

    assert event["type"] == "voice_speak"
    assert event["payload"] == {
        "user_id": "user-2",
        "text": "该喝水啦",
        "prompt": False,
        "phase": "speaking",
    }


def test_transition_voice_speak_event_shape(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pet_state_service, "tts", RemotePlayer())
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(
            pet_state_service.broadcast_voice, "user-2", "listening", "我在听"
        )
        websocket.receive_json()  # voice_text
        event = websocket.receive_json()

    assert event["type"] == "voice_speak"
    assert event["payload"]["phase"] == "listening"
    assert event["payload"]["text"] == "我在听"


def test_voice_control_event_shape(client: TestClient) -> None:
    player = RemotePlayer()
    assert client.portal is not None
    with client.websocket_connect("/ws") as websocket:
        client.portal.call(player.pause)
        event = websocket.receive_json()

    assert event["type"] == "voice_control"
    assert event["payload"]["action"] == "pause"


def test_ws_rejects_nothing_and_stays_open(client: TestClient) -> None:
    """前端不发送业务消息，连接保持即可。"""

    with client.websocket_connect("/ws") as websocket:
        assert websocket is not None
