"""集成测试：语音时间管理全链路，无云端也可用（T062，FR-024）。"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import pomodoro as pomodoro_api
from app.models.task import (
    STATUS_COMPLETED,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_TIME_ENDED,
)
from app.services.alarms import create_alarm
from app.services.points import get_points_summary
from app.services.scheduler import Scheduler
from app.services.tasks import complete_task, confirm_start, create_task
from app.services.users import create_user

START = datetime(2026, 11, 9, 9, 0, 31)


class Clock:
    def __init__(self, start: datetime) -> None:
        self.value = start

    def now(self) -> datetime:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value = self.value + timedelta(seconds=seconds)


async def test_task_lifecycle_offline(db_session: Session) -> None:
    """建任务 → 预提醒 → 确认 → 倒计时 → 结束 → 完成 → 积分。"""

    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    clock = Clock(START)
    scheduler = Scheduler(clock=clock.now)

    task = create_task(
        db_session,
        user_id=user.id,
        name="写作业",
        duration_minutes=30,
        start_at=datetime(2026, 11, 9, 9, 1, 30),
        now=clock.now(),
    )

    events = await scheduler.tick(db_session)
    assert any(event.type == "task_reminder" for event in events)
    assert task.status == STATUS_REMINDER_UNCONFIRMED

    countdown = confirm_start(db_session, task.id, now=clock.now())
    assert countdown.ends_at == datetime(2026, 11, 9, 9, 30, 31)

    clock.advance(30 * 60 + 1)
    await scheduler.tick(db_session)
    assert task.status == STATUS_TIME_ENDED

    completed, awarded, ancestor_makeup = complete_task(db_session, task.id, now=clock.now())
    assert completed.status == STATUS_COMPLETED
    assert awarded == 30 - 18  # 归零时已发参与分 18，此处补足
    assert ancestor_makeup == 0

    summary = get_points_summary(db_session, user_id=user.id)
    assert summary["points_total"] == 30


async def test_alarm_fires_over_websocket(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    clock = Clock(datetime(2026, 11, 9, 9, 0, 0))
    scheduler = Scheduler(clock=clock.now)
    create_alarm(
        db_session,
        user_id=user.id,
        trigger_time=datetime(2026, 11, 9, 9, 0).time(),
        repeat_rule="once",
        now=clock.now(),
    )
    assert client.portal is not None

    with client.websocket_connect("/ws") as websocket:
        client.portal.call(scheduler.tick, db_session)
        event = None
        for _ in range(5):
            candidate = websocket.receive_json()
            if candidate["type"] == "alarm_fired":
                event = candidate
                break

    assert event is not None
    assert event["payload"]["user_id"] == user.id


def test_task_rest_endpoints(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, name="小美", wake_word="小卡小卡")

    created = client.post(
        "/api/tasks",
        json={"user_id": user.id, "name": "写作业", "duration_minutes": 30, "start_at": None},
    )
    assert created.status_code == 200
    task_id = created.json()["data"]["id"]
    assert "写作业" in created.json()["data"]["confirm_text"]

    listed = client.get(f"/api/tasks?user_id={user.id}").json()["data"]
    assert [item["id"] for item in listed] == [task_id]

    started = client.post(f"/api/tasks/{task_id}/confirm-start").json()["data"]
    assert started["countdown_id"]
    assert started["ends_at"]

    cancelled = client.post(f"/api/tasks/{task_id}/cancel", json={"remark": "不想写了"})
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["points_awarded"] >= 0


def test_status_summary(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    client.post(
        "/api/alarms",
        json={"user_id": user.id, "trigger_time": "07:00", "repeat_rule": "daily"},
    )
    client.post(
        "/api/tasks",
        json={"user_id": user.id, "name": "写作业", "duration_minutes": 30, "start_at": None},
    )

    data = client.get(f"/api/status-summary?user_id={user.id}").json()["data"]

    assert data["has_alarm"] is True
    assert data["pending_task_count"] == 1
    assert data["countdown"] is None


def test_pomodoro_start_stop(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    events: list[tuple[str, dict[str, object], str | None]] = []

    async def record(event_type: str, payload: dict[str, object], user_id: str | None) -> None:
        events.append((event_type, payload, user_id))

    monkeypatch.setattr(pomodoro_api, "publish", record)

    started = client.post("/api/pomodoro/start", json={"user_id": user.id})
    assert started.status_code == 200
    payload = started.json()["data"]
    assert payload["phase"] == "focus"
    assert payload["ends_at"]

    stopped = client.post(f"/api/pomodoro/{payload['session_id']}/stop")
    assert stopped.status_code == 200
    assert stopped.json()["data"]["rounds_completed"] == 0
    assert (
        "pomodoro_stopped",
        {"pomodoro_session_id": payload["session_id"], "rounds_completed": 0},
        user.id,
    ) in events
    assert any(
        event_type == "countdown"
        and event_payload.get("pomodoro_session_id") == payload["session_id"]
        and event_payload.get("status") == "cancelled"
        and user_id == user.id
        for event_type, event_payload, user_id in events
    )


def test_countdown_remaining_is_consistent_with_end_time(
    client: TestClient, db_session: Session
) -> None:
    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    created = client.post(
        "/api/tasks",
        json={"user_id": user.id, "name": "背书", "duration_minutes": 10, "start_at": None},
    ).json()["data"]
    client.post(f"/api/tasks/{created['id']}/confirm-start")

    summary = client.get(f"/api/status-summary?user_id={user.id}").json()["data"]

    countdown = summary["countdown"]
    assert countdown is not None
    assert countdown["status"] == "running"
    assert 0 < countdown["remaining_seconds"] <= 600
    ends_at = datetime.fromisoformat(countdown["ends_at"])
    assert abs((ends_at - datetime.now(UTC)).total_seconds() - 600) < 30
