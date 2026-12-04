"""契约测试：浏览器麦克风调试通道默认关闭、模型未就绪时友好报错。"""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings


def test_debug_config_reports_browser_mic(client: TestClient) -> None:
    data = client.get("/api/debug/config").json()["data"]

    assert data["browser_mic"] is False
    assert "voice_enabled" in data


def test_debug_mic_ws_rejected_when_disabled(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as excinfo,
        client.websocket_connect("/ws/debug/mic") as websocket,
    ):
        websocket.receive_json()

    assert excinfo.value.code == 4404


def test_debug_mic_reports_model_error_when_enabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "debug_browser_mic", True)
    monkeypatch.setattr(settings, "vosk_model_path", "")

    with client.websocket_connect("/ws/debug/mic") as websocket:
        message = websocket.receive_json()

    assert message["type"] == "error"
    assert "模型" in message["message"]
