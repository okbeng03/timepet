"""单元测试：番茄钟独立运行、阶段切换与拆分任务静默切换（T061）。"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.countdown import PHASE_BREAK, PHASE_FOCUS
from app.models.pomodoro import PomodoroSession
from app.models.task import STATUS_IN_PROGRESS, STATUS_TIME_ENDED
from app.services.pomodoro import start_pomodoro, stop_pomodoro
from app.services.scheduler import Scheduler
from app.services.tasks import apply_task_split, confirm_start, create_task
from app.services.users import create_user

NOW = datetime(2026, 11, 9, 9, 0, 0)


class RecordingBroadcaster:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, object], str | None]] = []

    async def __call__(
        self, event_type: str, payload: dict[str, object], user_id: str | None = None
    ) -> None:
        self.events.append((event_type, payload, user_id))


class Clock:
    def __init__(self, start: datetime) -> None:
        self.value = start

    def now(self) -> datetime:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value = self.value + timedelta(seconds=seconds)


async def test_independent_pomodoro_switches_phases(db_session: Session) -> None:
    clock = Clock(NOW)
    broadcaster = RecordingBroadcaster()
    scheduler = Scheduler(clock=clock.now, broadcast=broadcaster)

    session, countdown = start_pomodoro(db_session, user_id="u1", now=NOW)
    assert session.status == "focusing"
    assert countdown.phase == PHASE_FOCUS
    assert countdown.total_seconds == 25 * 60

    clock.advance(25 * 60 + 1)
    await scheduler.tick(db_session)

    from app.models.countdown import Countdown

    break_countdown = (
        db_session.query(Countdown)
        .filter(Countdown.pomodoro_session_id == session.id, Countdown.phase == PHASE_BREAK)
        .one()
    )
    assert session.status == "breaking"
    assert break_countdown.total_seconds == 5 * 60
    # 独立番茄钟有语音提示
    assert any(kind == "voice_text" for kind, _, _ in broadcaster.events)


async def test_break_end_starts_next_focus_and_counts_round(db_session: Session) -> None:
    clock = Clock(NOW)
    scheduler = Scheduler(clock=clock.now)

    session, _ = start_pomodoro(db_session, user_id="u1", now=NOW)
    clock.advance(25 * 60 + 1)
    await scheduler.tick(db_session)
    clock.advance(5 * 60 + 1)
    await scheduler.tick(db_session)

    assert session.rounds_completed == 1
    assert session.status == "focusing"

    from app.models.countdown import Countdown

    focus_countdowns = (
        db_session.query(Countdown)
        .filter(Countdown.pomodoro_session_id == session.id, Countdown.phase == PHASE_FOCUS)
        .all()
    )
    assert len(focus_countdowns) == 2


async def test_task_pomodoro_switch_announces(db_session: Session) -> None:
    clock = Clock(NOW)
    broadcaster = RecordingBroadcaster()
    scheduler = Scheduler(clock=clock.now, broadcast=broadcaster)

    session, _ = start_pomodoro(db_session, user_id="u1", task_id="task-1", now=NOW)
    clock.advance(25 * 60 + 1)
    await scheduler.tick(db_session)

    assert session.status == "breaking"
    # 关联任务的番茄钟切换也要语音播报
    assert any(
        kind == "voice_text" and payload.get("text") == "休息一下，动一动吧"
        for kind, payload, _ in broadcaster.events
    )
    assert any(kind == "pomodoro" for kind, _, _ in broadcaster.events)


async def test_task_pomodoro_finishes_after_focus_seconds_accumulate(
    db_session: Session,
) -> None:
    user = create_user(db_session, name="小美", wake_word="小卡小卡")
    clock = Clock(NOW)
    broadcaster = RecordingBroadcaster()
    scheduler = Scheduler(clock=clock.now, broadcast=broadcaster)
    task = create_task(
        db_session,
        user_id=user.id,
        name="写作业",
        duration_minutes=60,
        start_at=NOW,
        now=NOW,
    )
    apply_task_split(db_session, task, [{"name": "第一段", "minutes": 25}])
    confirm_start(db_session, task.id, now=NOW)

    clock.advance(25 * 60 + 1)
    await scheduler.tick(db_session)
    db_session.refresh(task)
    assert task.status == STATUS_IN_PROGRESS

    for _ in range(2):
        clock.advance(5 * 60 + 1)
        await scheduler.tick(db_session)
        clock.advance(25 * 60 + 1)
        await scheduler.tick(db_session)

    db_session.refresh(task)
    assert task.status == STATUS_TIME_ENDED
    session = (
        db_session.query(PomodoroSession).filter(PomodoroSession.task_id == task.id).one()
    )
    assert session.status == "finished"
    assert any(
        kind == "voice_text" and "休息一下" in str(payload.get("text"))
        for kind, payload, _ in broadcaster.events
    )
    assert any(
        kind == "voice_text" and "休息好啦" in str(payload.get("text"))
        for kind, payload, _ in broadcaster.events
    )


def test_stop_pomodoro_cancels_running_countdown(db_session: Session) -> None:
    session, countdown = start_pomodoro(db_session, user_id="u1", now=NOW)

    rounds = stop_pomodoro(db_session, session_id=session.id, now=NOW + timedelta(minutes=5))

    assert rounds == session.rounds_completed
    assert session.status == "finished"
    db_session.refresh(countdown)
    assert countdown.status == "cancelled"


@pytest.mark.parametrize("minutes", [0, 181])
def test_pomodoro_duration_validation(db_session: Session, minutes: int) -> None:
    from app.core.errors import ValidationError

    with pytest.raises(ValidationError):
        start_pomodoro(db_session, user_id="u1", focus_minutes=minutes, now=NOW)
