"""设备上行会话/轮次后，管理端按对话查看完整上下文。"""

from typing import Any

from fastapi.testclient import TestClient


def _item(
    entity_type: str,
    entity_id: str,
    payload: dict[str, Any],
    updated_at: str = "2026-12-07T10:00:00",
) -> dict[str, Any]:
    return {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "op": "upsert",
        # device 端 SyncEngine 实际发送的是带 updated_at 的外层包装
        "payload": {"updated_at": updated_at, "payload": payload},
        "updated_at": updated_at,
    }


def _items() -> list[dict[str, Any]]:
    return [
        _item(
            "conversation",
            "conv-1",
            {
                "device_id": "conv-1",
                "user_id": "u-1",
                "topic": "chat",
                "started_at": "2026-12-07T09:59:00",
                "last_interaction_at": "2026-12-07T10:00:00",
                "status": "active",
                "close_reason": None,
                "summary": None,
            },
        ),
        _item(
            "llm_record",
            "rec-1",
            {
                "device_record_id": "rec-1",
                "user_id": "u-1",
                "session_id": "conv-1",
                "capability": "chat",
                "model": "demo",
                "prompt_summary": "今天几点写作业",
                "response_summary": "我们一起安排吧",
                "safety_verdict": "pass",
                "latency_ms": 320,
            },
        ),
        _item(
            "conversation_turn",
            "turn-1",
            {
                "device_id": "turn-1",
                "conversation_id": "conv-1",
                "user_id": "u-1",
                "role": "user",
                "text": "今天几点写作业",
                "raw_text": None,
                "intent": "create_task",
                "capability": None,
                "slots": {"time": "19:00"},
                "source": "wake",
                "matched_phrase": "小宠小宠",
                "wake_attempt_id": None,
                "llm_record_id": "rec-1",
                "verdict": None,
                "failed": False,
                "latency_ms": 0,
                "created_at": "2026-12-07T09:59:10",
            },
        ),
        _item(
            "conversation_turn",
            "turn-2",
            {
                "device_id": "turn-2",
                "conversation_id": "conv-1",
                "user_id": "u-1",
                "role": "assistant",
                "text": "我们一起安排吧",
                "raw_text": None,
                "intent": "create_task",
                "capability": "chat",
                "slots": {},
                "source": "wake",
                "matched_phrase": None,
                "wake_attempt_id": None,
                "llm_record_id": "rec-1",
                "verdict": "pass",
                "failed": False,
                "latency_ms": 320,
                "created_at": "2026-12-07T09:59:12",
            },
        ),
        _item(
            "conversation",
            "conv-1",
            {
                "device_id": "conv-1",
                "status": "closed",
                "close_reason": "gap",
                "summary": "安排作业时间",
                "last_interaction_at": "2026-12-07T10:00:00",
            },
            updated_at="2026-12-07T10:01:00",
        ),
    ]


def test_conversation_sync_visible_in_admin(
    client: TestClient, admin_headers: dict[str, str], device_headers: dict[str, str]
) -> None:
    first = client.post("/sync/upsert", json={"items": _items()}, headers=device_headers)
    assert first.json()["rejected"] == []
    assert first.json()["accepted"]

    listed = client.get(
        "/admin/api/conversations", params={"user_id": "u-1"}, headers=admin_headers
    ).json()["data"]
    assert len(listed) == 1
    assert listed[0]["id"] == "conv-1"
    assert listed[0]["status"] == "closed"
    assert listed[0]["turn_count"] == 2

    detail = client.get("/admin/api/conversations/conv-1", headers=admin_headers).json()["data"]
    assert [turn["id"] for turn in detail["turns"]] == ["turn-1", "turn-2"]
    assert detail["turns"][0]["intent"] == "create_task"
    assert detail["turns"][0]["source"] == "wake"
    assert detail["turns"][0]["slots"] == {"time": "19:00"}
    assert detail["turns"][0]["llm_record"]["model"] == "demo"
    assert detail["turns"][0]["llm_record"]["safety_verdict"] == "pass"

    client.post("/sync/upsert", json={"items": _items()}, headers=device_headers)
    again = client.get("/admin/api/conversations", headers=admin_headers).json()["data"]
    assert len(again) == 1
    assert again[0]["turn_count"] == 2


def test_conversation_detail_not_found(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.get("/admin/api/conversations/missing", headers=admin_headers)
    assert response.status_code == 404


def test_partial_payload_does_not_break_sync(
    client: TestClient, admin_headers: dict[str, str], device_headers: dict[str, str]
) -> None:
    items = [
        _item("llm_record", "rec-min", {"device_record_id": "rec-min"}),
        _item(
            "conversation",
            "conv-bad",
            {"device_id": "conv-bad", "user_id": {"invalid": "type"}, "topic": "chat"},
        ),
    ]
    response = client.post("/sync/upsert", json={"items": items}, headers=device_headers)
    assert response.status_code == 200
    assert response.json()["accepted"] == ["rec-min", "conv-bad"]

    records = client.get("/admin/api/llm-records", headers=admin_headers).json()["data"]
    by_id = {record["device_record_id"]: record for record in records}
    assert by_id["rec-min"]["capability"] == "chat"

    conversations = client.get(
        "/admin/api/conversations", headers=admin_headers
    ).json()["data"]
    assert all(item["id"] != "conv-bad" for item in conversations)
