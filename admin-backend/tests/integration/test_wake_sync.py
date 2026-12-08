"""设备上行唤起尝试后，管理端统计覆盖全部用户并支持按用户查看。"""

from typing import Any

from fastapi.testclient import TestClient


def _wake_item(entity_id: str, user_id: str, kind: str, outcome: str) -> dict[str, Any]:
    return {
        "entity_type": "wake_attempt",
        "entity_id": entity_id,
        "op": "upsert",
        "payload": {
            "updated_at": "2026-12-07T10:00:00",
            "payload": {
                "device_id": entity_id,
                "user_id": user_id,
                "kind": kind,
                "outcome": outcome,
                "wake_word": "满满满",
            },
        },
        "updated_at": "2026-12-07T10:00:00",
    }


def test_wake_sync_feeds_all_user_stats(
    client: TestClient, admin_headers: dict[str, str], device_headers: dict[str, str]
) -> None:
    items = [
        _wake_item("w1", "u-1", "intent", "success"),
        _wake_item("w2", "u-1", "misfire", "false_accept"),
        _wake_item("w3", "u-2", "miss", "no_match"),
        _wake_item("w4", "u-2", "ambiguous", "ambiguous"),
    ]
    client.post("/sync/upsert", json={"items": items}, headers=device_headers)

    stats = client.get(
        "/admin/api/data/wake-attempts/stats", headers=admin_headers
    ).json()["data"]
    assert stats["total"] == 4
    assert stats["ambiguous"] == 1
    assert stats["misfire_rate"] == 1 / 3
    assert stats["miss_rate"] == 1 / 3

    by_user = {row["user_id"]: row for row in stats["by_user"]}
    assert by_user["u-1"]["total"] == 2
    assert by_user["u-2"]["ambiguous"] == 1

    one_user = client.get(
        "/admin/api/data/wake-attempts/stats",
        params={"user_id": "u-1"},
        headers=admin_headers,
    ).json()["data"]
    assert one_user["total"] == 2
    assert [row["user_id"] for row in one_user["by_user"]] == ["u-1"]

    client.post("/sync/upsert", json={"items": items}, headers=device_headers)
    again = client.get(
        "/admin/api/data/wake-attempts/stats", headers=admin_headers
    ).json()["data"]
    assert again["total"] == 4


def _diagnostic_item(
    entity_id: str,
    *,
    outcome: str,
    kind: str,
    context: str,
    similarity: float,
    user_id: str = "u-1",
    text: str = "欧布讲故事",
    had_command: bool = True,
    latency_ms: int = 0,
    wake_word: str = "欧布",
) -> dict[str, Any]:
    return {
        "entity_type": "wake_attempt",
        "entity_id": entity_id,
        "op": "upsert",
        "payload": {
            "updated_at": "2026-12-07T10:00:00",
            "payload": {
                "device_id": entity_id,
                "user_id": user_id,
                "outcome": outcome,
                "kind": kind,
                "context": context,
                "similarity": similarity,
                "nearest_wake_word": "欧布" if similarity > 0 else None,
                "utterance_text": text,
                "wake_word": wake_word,
                "had_command": had_command,
                "latency_ms": latency_ms,
            },
        },
        "updated_at": "2026-12-07T10:00:00",
    }


def test_wake_diagnostics_and_config(
    client: TestClient, admin_headers: dict[str, str], device_headers: dict[str, str]
) -> None:
    items = [
        _diagnostic_item(
            "d1", outcome="success", kind="intent", context="standby",
            similarity=1.0, had_command=True, latency_ms=100,
        ),
        _diagnostic_item(
            "d2", outcome="success", kind="intent", context="standby",
            similarity=1.0, had_command=False, latency_ms=300,
        ),
        _diagnostic_item(
            "d3", outcome="no_match", kind="miss", context="standby",
            similarity=0.8, text="欧布讲故是",
        ),
        _diagnostic_item(
            "d4", outcome="success", kind="intent", context="standby",
            similarity=1.0, latency_ms=200,
        ),
        _diagnostic_item(
            "d5", outcome="success", kind="intent", context="follow_up", similarity=1.0,
        ),
        _diagnostic_item(
            "d6", outcome="ambiguous", kind="ambiguous", context="standby",
            similarity=0.9, wake_word="欧布、卡皮",
        ),
    ]
    response = client.post("/sync/upsert", json={"items": items}, headers=device_headers)
    assert response.json()["rejected"] == []

    stats = client.get(
        "/admin/api/data/wake-attempts/stats", headers=admin_headers
    ).json()["data"]
    assert stats["wake_total"] == 4
    assert stats["excluded"] == 1
    assert stats["no_command_rate"] == 1 / 3
    assert stats["retry_successes"] == 1
    assert stats["retry_rate"] == 0.3333333333333333
    assert stats["latency_p50_ms"] == 200
    assert stats["latency_p95_ms"] == 300
    assert stats["failures"][0]["classification"] is None
    assert stats["failures"][0]["similarity"] == 0.8

    updated = client.put(
        "/admin/api/data/wake-config",
        json={"similarity_threshold": 0.7, "classification_enabled": True},
        headers=admin_headers,
    ).json()["data"]
    assert updated["classification_enabled"] is True

    classified = client.get(
        "/admin/api/data/wake-attempts/stats", headers=admin_headers
    ).json()["data"]
    assert classified["failures"][0]["classification"] == "suspected_miss"


def test_legacy_wake_payload_is_mapped(
    client: TestClient, admin_headers: dict[str, str], device_headers: dict[str, str]
) -> None:
    legacy = {
        "entity_type": "wake_attempt",
        "entity_id": "w-old",
        "op": "upsert",
        "payload": {
            "updated_at": "2026-12-04T06:31:15",
            "payload": {
                "user_id": "u-1",
                "outcome": "false_accept",
                "matched_phrase": "欧布",
            },
        },
        "updated_at": "2026-12-04T06:31:15",
    }
    response = client.post("/sync/upsert", json={"items": [legacy]}, headers=device_headers)
    assert response.json()["accepted"] == ["w-old"]

    rows = client.get(
        "/admin/api/data/wake-attempts", params={"user_id": "u-1"}, headers=admin_headers
    ).json()["data"]
    assert rows == [{"id": rows[0]["id"], "kind": "misfire", "wake_word": "欧布"}]
