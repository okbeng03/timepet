"""契约测试：管理端同步协议（T015 / sync-api.md）。"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.sync_inbox import SyncInbox
from app.services.versioning import bump_version


def _item(entity_id: str = "t-1", updated_at: str = "2026-11-06T09:00:00") -> dict[str, Any]:
    return {
        "entity_type": "task",
        "entity_id": entity_id,
        "op": "upsert",
        "payload": {"name": "写作业"},
        "updated_at": updated_at,
    }


def test_upsert_requires_device_token(client: TestClient) -> None:
    response = client.post("/sync/upsert", json={"items": [_item()]})
    assert response.status_code == 401
    assert response.json()["code"] == 4010


def test_upsert_accepts_item(
    client: TestClient, db_session: Session, device_headers: dict[str, str]
) -> None:
    response = client.post("/sync/upsert", json={"items": [_item()]}, headers=device_headers)

    assert response.status_code == 200
    assert response.json() == {"accepted": ["t-1"], "rejected": []}
    assert db_session.scalar(select(func.count()).select_from(SyncInbox)) == 1


def test_upsert_is_idempotent(
    client: TestClient, db_session: Session, device_headers: dict[str, str]
) -> None:
    payload = {"items": [_item(updated_at="2026-11-06T09:00:00")]}
    first = client.post("/sync/upsert", json=payload, headers=device_headers)
    second = client.post("/sync/upsert", json=payload, headers=device_headers)

    assert first.json()["accepted"] == ["t-1"]
    assert second.json()["accepted"] == ["t-1"]
    assert db_session.scalar(select(func.count()).select_from(SyncInbox)) == 1


def test_upsert_rejects_unknown_entity_type(
    client: TestClient, device_headers: dict[str, str]
) -> None:
    bad = _item() | {"entity_type": "unknown_entity"}
    response = client.post("/sync/upsert", json={"items": [bad]}, headers=device_headers)

    assert response.json()["accepted"] == []
    assert response.json()["rejected"][0]["reason"] == "unknown_entity_type"


def test_pull_returns_304_when_no_new_version(
    client: TestClient, device_headers: dict[str, str]
) -> None:
    response = client.get("/sync/pull", params={"since_version": 0}, headers=device_headers)
    assert response.status_code == 304


def test_pull_returns_config_after_bump(
    client: TestClient, db_session: Session, device_headers: dict[str, str]
) -> None:
    bump_version(db_session)

    response = client.get("/sync/pull", params={"since_version": 0}, headers=device_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == 1
    assert {
        "date",
        "status",
        "time",
        "countdown",
        "pet",
        "voice",
        "greeting",
        "scene",
    } <= {item["key"] for item in body["ui"]["components"]}


def test_sync_status(
    client: TestClient, db_session: Session, device_headers: dict[str, str]
) -> None:
    client.post("/sync/upsert", json={"items": [_item()]}, headers=device_headers)

    response = client.get("/sync/status", headers=device_headers)

    assert response.status_code == 200
    assert response.json()["inbox_count"] == 1
    assert response.json()["version"] == 0
