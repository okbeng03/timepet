"""单元测试：调度器 tick / 恢复 / 重复规则 / 贪睡 / 跨午夜（T059）。"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from app.models.alarm import REPEAT_DAILY, REPEAT_ONCE, REPEAT_WEEKDAY, Alarm
from app.models.task import STATUS_REMINDER_UNCONFIRMED, STATUS_TIME_ENDED
from app.services.alarms import create_alarm
from app.services.reminder_queue import ReminderQueue
from app.services.runtime_state import runtime_state
from app.services.scheduler import Scheduler
from app.services.tasks import confirm_start, create_task
from timepet_core import database as core_db


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> datetime:
        self._now = self._now + timedelta(seconds=seconds)
        return self._now


class RecordingBroadcaster:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, object], str | None]] = []

    async def __call__(
        self, event_type: str, payload: dict[str, object], user_id: str | None = None
    ) -> None:
        self.events.append((event_type, payload, user_id))


def make_scheduler(clock: FakeClock) -> tuple[Scheduler, RecordingBroadcaster]:
    broadcaster = RecordingBroadcaster()
    return Scheduler(clock=clock.now, broadcast=broadcaster), broadcaster


async def test_pre_start_reminder_fires_one_minute_before(db_session: Session) -> None:
    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 31))
    task = create_task(
        db_session,
        user_id="u1",
        name="练琴",
        duration_minutes=30,
        start_at=datetime(2026, 11, 9, 8, 1, 30),
    )
    scheduler, broadcaster = make_scheduler(clock)

    events = await scheduler.tick(db_session)

    assert ("task_reminder", "pre_start") in [
        (event.type, event.payload.get("kind")) for event in events
    ]
    assert task.status == STATUS_REMINDER_UNCONFIRMED
    assert any(name == "task_reminder" for name, _, _ in broadcaster.events)


async def test_start_due_reminds_again(db_session: Session) -> None:
    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 31))
    task = create_task(
        db_session,
        user_id="u1",
        name="练琴",
        duration_minutes=30,
        start_at=datetime(2026, 11, 9, 8, 1, 30),
    )
    scheduler, _ = make_scheduler(clock)
    await scheduler.tick(db_session)

    clock.advance(60)
    events = await scheduler.tick(db_session)

    kinds = [event.payload.get("kind") for event in events if event.type == "task_reminder"]
    assert kinds == ["start_due"]
    assert task.status == STATUS_REMINDER_UNCONFIRMED


async def test_countdown_end_marks_time_ended_and_broadcasts(db_session: Session) -> None:
    from app.services.users import create_user

    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 0))
    task = create_task(
        db_session,
        user_id=user.id,
        name="写作业",
        duration_minutes=30,
        start_at=datetime(2026, 11, 9, 8, 0, 0),
    )
    from app.models.task import transition_task

    transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    confirm_start(db_session, task.id, now=clock.now())
    scheduler, broadcaster = make_scheduler(clock)

    clock.advance(30 * 60 + 1)
    events = await scheduler.tick(db_session)

    assert task.status == STATUS_TIME_ENDED
    countdown_events = [event for event in events if event.type == "countdown"]
    assert countdown_events and countdown_events[0].payload["status"] == "finished"
    assert any(event.type == "voice_text" for event in events)
    assert any(
        event.type == "points" and event.payload["reason"] == "task_participant"
        for event in events
    )


async def test_time_ended_settles_points_and_timeout_only_marks_status(db_session: Session) -> None:
    from app.services.users import create_user

    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 0))
    task = create_task(
        db_session,
        user_id=user.id,
        name="写作业",
        duration_minutes=30,
        start_at=datetime(2026, 11, 9, 8, 0, 0),
    )
    from app.models.task import transition_task

    transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    confirm_start(db_session, task.id, now=clock.now())
    scheduler, _ = make_scheduler(clock)

    clock.advance(30 * 60 + 1)
    ended_events = await scheduler.tick(db_session)
    assert task.status == STATUS_TIME_ENDED
    assert any(event.type == "points" for event in ended_events)

    clock.advance(5 * 60 + 1)
    events = await scheduler.tick(db_session)

    from app.models.task import STATUS_ENDED_UNCONFIRMED

    assert task.status == STATUS_ENDED_UNCONFIRMED
    assert not any(event.type == "points" for event in events)


async def test_daily_alarm_fires_and_rolls_to_next_day(db_session: Session) -> None:
    clock = FakeClock(datetime(2026, 11, 9, 6, 59, 59))
    alarm = create_alarm(
        db_session,
        user_id="u1",
        trigger_time=time(7, 0),
        repeat_rule=REPEAT_DAILY,
        now=clock.now(),
    )
    scheduler, _ = make_scheduler(clock)

    assert await scheduler.tick(db_session) == []

    clock.advance(1)
    events = await scheduler.tick(db_session)

    assert [event.type for event in events].count("alarm_fired") == 1
    assert alarm.enabled is True
    assert alarm.next_trigger_at == datetime(2026, 11, 10, 7, 0)


async def test_weekday_alarm_skips_weekend(db_session: Session) -> None:
    # 2026-11-06 是周五
    clock = FakeClock(datetime(2026, 11, 6, 7, 0, 0))
    alarm = create_alarm(
        db_session,
        user_id="u1",
        trigger_time=time(7, 0),
        repeat_rule=REPEAT_WEEKDAY,
        now=clock.now(),
    )
    scheduler, _ = make_scheduler(clock)

    await scheduler.tick(db_session)

    # 下一个工作日为周一 2026-11-09
    assert alarm.next_trigger_at == datetime(2026, 11, 9, 7, 0)


async def test_once_alarm_disabled_after_fire(db_session: Session) -> None:
    clock = FakeClock(datetime(2026, 11, 9, 7, 0, 0))
    alarm = create_alarm(
        db_session,
        user_id="u1",
        trigger_time=time(7, 0),
        repeat_rule="once",
        now=clock.now(),
    )
    scheduler, _ = make_scheduler(clock)

    await scheduler.tick(db_session)

    assert alarm.enabled is False
    assert alarm.next_trigger_at is None


async def test_snooze_delays_next_trigger(db_session: Session) -> None:
    clock = FakeClock(datetime(2026, 11, 9, 7, 0, 0))
    from app.services.alarms import snooze_alarm

    alarm = create_alarm(
        db_session,
        user_id="u1",
        trigger_time=time(7, 0),
        repeat_rule="once",
        now=clock.now(),
    )
    scheduler, broadcaster = make_scheduler(clock)
    await scheduler.tick(db_session)
    assert alarm.enabled is False

    snooze_alarm(db_session, alarm.id, minutes=5, now=clock.now())
    assert alarm.enabled is True
    assert alarm.next_trigger_at == datetime(2026, 11, 9, 7, 5)

    clock.advance(5 * 60)
    events = await scheduler.tick(db_session)
    assert any(event.type == "alarm_fired" for event in events)
    assert alarm.enabled is False


async def test_restore_recomputes_missing_next_trigger(db_session: Session) -> None:
    alarm = Alarm(
        user_id="u1",
        trigger_time=time(7, 0),
        repeat_rule=REPEAT_DAILY,
        enabled=True,
        next_trigger_at=None,
    )
    db_session.add(alarm)
    db_session.commit()

    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 0))
    scheduler, _ = make_scheduler(clock)
    assert scheduler.restore(db_session) == 1
    assert alarm.next_trigger_at == datetime(2026, 11, 10, 7, 0)


def test_restore_repairs_legacy_timezone_alarm(
    monkeypatch: pytest.MonkeyPatch, db_session: Session
) -> None:
    monkeypatch.setattr(core_db, "_local_tz", lambda: ZoneInfo("Asia/Shanghai"))
    alarm = Alarm(
        user_id="u1",
        trigger_time=time(15, 50),
        repeat_rule=REPEAT_ONCE,
        enabled=True,
        next_trigger_at=datetime(2026, 11, 9, 15, 50),
    )
    db_session.add(alarm)
    db_session.commit()

    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 0))
    scheduler, _ = make_scheduler(clock)
    assert scheduler.restore(db_session) == 1
    assert alarm.next_trigger_at == datetime(2026, 11, 10, 7, 50)


async def test_task_reminder_is_silenced_during_pending_interaction(
    db_session: Session,
) -> None:
    task = create_task(db_session, user_id="u1", name="跳绳", duration_minutes=10)
    confirm_start(db_session, task.id)
    task.status = STATUS_REMINDER_UNCONFIRMED
    task.start_at = datetime(2026, 11, 9, 7, 59)
    db_session.commit()
    clock = FakeClock(datetime(2026, 11, 9, 8, 0, 0))
    scheduler, _ = make_scheduler(clock)

    runtime_state.set_pending_interaction("u1", True)
    silenced = await scheduler.tick(db_session)
    assert not any(event.type == "task_reminder" for event in silenced)

    runtime_state.set_pending_interaction("u1", False)
    events = await scheduler.tick(db_session)
    assert any(event.type == "task_reminder" for event in events)


def test_pre_start_reminder_uses_planned_local_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(core_db, "_local_tz", lambda: ZoneInfo("Asia/Shanghai"))

    message = ReminderQueue().enqueue_event(
        "task_reminder",
        {
            "name": "跳绳",
            "kind": "pre_start",
            "start_at": "2026-11-09T01:43:00+00:00",
        },
        "u1",
    )

    assert message == "计划 09:43 开始的跳绳任务即将开始"
