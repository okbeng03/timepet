"""设备上行 + 管理端配置 pull 下发闭环（T147）。"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings


def test_upsert_then_pull_admin_config(
    client: TestClient,
    db_session: Session,
    admin_headers: dict[str, str],
    device_headers: dict[str, str],
) -> None:
    assert settings.device_token

    accepted = client.post(
        "/sync/upsert",
        json={
            "items": [
                {
                    "entity_type": "llm_record",
                    "entity_id": "d-rec-1",
                    "op": "upsert",
                    "payload": {"capability": "chat", "model": "demo"},
                    "updated_at": "2026-11-17T10:00:00",
                }
            ]
        },
        headers=device_headers,
    ).json()
    assert accepted["accepted"] == ["d-rec-1"]

    client.put(
        "/admin/api/data/usage-limits",
        json={"user_id": "u-1", "daily_chat_count": 2},
        headers=admin_headers,
    )
    status = client.get("/admin/api/sync/status", headers=admin_headers).json()["data"]
    pulled = client.get(
        "/sync/pull", params={"since_version": 0}, headers=device_headers
    ).json()
    assert pulled["version"] == status["version"]
    assert any(item["daily_chat_count"] == 2 for item in pulled["usage_limits"])
    assert pulled["ui"]["schema"] is not None
