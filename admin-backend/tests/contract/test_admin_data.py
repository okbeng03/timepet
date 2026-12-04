"""任务/闹钟/积分/限额/误唤醒统计管理端点（T112）。"""

from fastapi.testclient import TestClient


def _create_user(client: TestClient, headers: dict[str, str]) -> str:
    body = client.post(
        "/admin/api/users",
        json={"name": "小满", "wake_word": "满满满"},
        headers=headers,
    ).json()
    return str(body["data"]["id"])


def test_tasks_and_alarms(client: TestClient, admin_headers: dict[str, str]) -> None:
    user_id = _create_user(client, admin_headers)
    task = client.post(
        "/admin/api/data/tasks",
        json={"user_id": user_id, "name": "写作业", "duration_minutes": 25},
        headers=admin_headers,
    ).json()
    assert task["code"] == 0
    tasks = client.get(
        "/admin/api/data/tasks", params={"user_id": user_id}, headers=admin_headers
    ).json()
    assert any(item["name"] == "写作业" for item in tasks["data"])

    alarm = client.post(
        "/admin/api/data/alarms",
        json={"user_id": user_id, "time_str": "07:30", "enabled": True},
        headers=admin_headers,
    ).json()
    assert alarm["data"]["time_str"] == "07:30"


def test_points_adjust_and_usage_limits(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    user_id = _create_user(client, admin_headers)
    client.post(
        "/admin/api/data/points",
        json={"user_id": user_id, "delta": 10, "reason": "task_full"},
        headers=admin_headers,
    )
    adjusted = client.post(
        "/admin/api/data/points/adjust",
        json={"user_id": user_id, "delta": -4, "reason": "人工修正"},
        headers=admin_headers,
    ).json()
    assert adjusted["data"]["delta"] == -4
    points = client.get(
        "/admin/api/data/points", params={"user_id": user_id}, headers=admin_headers
    ).json()
    assert points["data"]["points_total"] == 6

    limit = client.put(
        "/admin/api/data/usage-limits",
        json={"user_id": user_id, "daily_chat_count": 3, "closing_script": "去玩吧"},
        headers=admin_headers,
    ).json()
    assert limit["data"]["daily_chat_count"] == 3


def test_wake_attempt_stats(client: TestClient, admin_headers: dict[str, str]) -> None:
    user_id = _create_user(client, admin_headers)
    for kind in ("intent", "misfire", "miss", "intent"):
        response = client.post(
            "/admin/api/data/wake-attempts",
            json={"user_id": user_id, "kind": kind, "wake_word": "满满满"},
            headers=admin_headers,
        )
        assert response.json()["code"] == 0

    stats = client.get(
        "/admin/api/data/wake-attempts/stats",
        params={"user_id": user_id},
        headers=admin_headers,
    ).json()
    assert stats["data"]["total"] == 4
    assert stats["data"]["misfire_rate"] == 0.25
    assert stats["data"]["miss_rate"] == 0.25
