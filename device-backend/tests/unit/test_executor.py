"""单元测试：语音意图执行分发（FR-005~FR-009）。"""

from collections.abc import Iterator
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.harness import providers
from app.models.alarm import REPEAT_ONCE, Alarm
from app.models.countdown import PHASE_FOCUS
from app.models.points import REASON_TASK_EARLY_COMPLETE
from app.models.task import (
    EXECUTION_POMODORO,
    EXECUTION_STANDARD,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_TIME_ENDED,
    Task,
    transition_task,
)
from app.models.user import User
from app.services import alarms as alarm_service
from app.services.countdown import running_for_task
from app.services.points import get_points_summary
from app.services.runtime_state import runtime_state
from app.services.tasks import create_task
from app.services.users import create_user
from app.voice import confirmer as confirmer_module
from app.voice import executor as executor_module
from app.voice.executor import execute_intent
from app.voice.intent import Intent
from timepet_core import database as core_db


class SplitLLM:
    async def complete(self, prompt: str) -> str:
        return '[{"name":"第一段","minutes":25},{"name":"第二段","minutes":25}]'


class UnavailableLLM:
    async def complete(self, prompt: str) -> str:
        raise providers.UnavailableError("cloud down")


@pytest.fixture()
def user(db_session: Session) -> User:
    return create_user(db_session, name="小美", wake_word="小卡小卡")


@pytest.fixture(autouse=True)
def _clear_confirmer() -> Iterator[None]:
    confirmer_module.confirmer._pending.clear()
    yield
    confirmer_module.confirmer._pending.clear()


async def test_add_task_executes_with_parsed_slots(db_session: Session, user: User) -> None:
    intent = Intent(name="add_task", slots={"duration_minutes": 30}, raw="写作业三十分钟")

    reply = await execute_intent(db_session, intent, user, command="写作业三十分钟")

    tasks = list(db_session.execute(select(Task).where(Task.user_id == user.id)).scalars())
    assert len(tasks) == 1
    assert tasks[0].name == "写作业"
    assert tasks[0].duration_minutes == 30
    assert reply is not None and "写作业" in reply


async def test_immediate_add_task_starts_without_reminder(
    db_session: Session, user: User
) -> None:
    reply = await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 20, "start_in_minutes": 0},
            raw="马上背书二十分钟",
        ),
        user,
        command="马上背书二十分钟",
    )

    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.name == "背书"
    assert task.status == STATUS_IN_PROGRESS
    assert running_for_task(db_session, task.id) is not None
    assert not confirmer_module.confirmer.has_pending(user.id)
    assert reply == "好，背书开始啦，倒计时已经走起来啦"


async def test_immediate_long_task_split_accept_starts_pomodoro(
    db_session: Session, user: User
) -> None:
    providers.set_llm_override(SplitLLM())
    reply = await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 60, "start_in_minutes": 0},
            raw="马上写作业六十分钟",
        ),
        user,
        command="马上写作业六十分钟",
    )

    assert reply == "这个任务比较长，要不要试试番茄专注呀？"
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_PENDING
    assert task.execution_mode == EXECUTION_STANDARD
    assert running_for_task(db_session, task.id) is None

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "确认", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，用番茄专注来做，写作业开始啦，倒计时已经走起来啦"
    db_session.refresh(task)
    assert task.status == STATUS_IN_PROGRESS
    assert task.execution_mode == EXECUTION_POMODORO
    countdown = running_for_task(db_session, task.id)
    assert countdown is not None
    assert countdown.pomodoro_session_id is not None


async def test_split_confirmation_uses_followup_session(
    db_session: Session, user: User
) -> None:
    providers.set_llm_override(SplitLLM())
    reply = await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 60, "start_in_minutes": 0},
            raw="马上写作业六十分钟",
        ),
        user,
        command="马上写作业六十分钟",
    )
    assert reply == "这个任务比较长，要不要试试番茄专注呀？"

    followup_session_factory = sessionmaker(
        bind=db_session.get_bind(), autoflush=False, expire_on_commit=False
    )
    with followup_session_factory() as followup_db:
        answer_reply, handled = await confirmer_module.confirmer.resolve(
            user.id, "确认", context=followup_db
        )

        assert handled is True
        assert answer_reply == "好，用番茄专注来做，写作业开始啦，倒计时已经走起来啦"
        task = followup_db.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
        assert task.status == STATUS_IN_PROGRESS
        assert task.execution_mode == EXECUTION_POMODORO
        countdown = running_for_task(followup_db, task.id)
        assert countdown is not None
        assert countdown.pomodoro_session_id is not None


async def test_immediate_long_task_split_reject_starts_standard_countdown(
    db_session: Session, user: User
) -> None:
    providers.set_llm_override(SplitLLM())
    reply = await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 60, "start_in_minutes": 0},
            raw="立刻写作业六十分钟",
        ),
        user,
        command="立刻写作业六十分钟",
    )

    assert reply == "这个任务比较长，要不要试试番茄专注呀？"
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_PENDING

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "不用", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，那先按普通倒计时来，写作业开始啦，倒计时已经走起来啦"
    db_session.refresh(task)
    assert task.status == STATUS_IN_PROGRESS
    assert task.execution_mode == EXECUTION_STANDARD
    countdown = running_for_task(db_session, task.id)
    assert countdown is not None
    assert countdown.pomodoro_session_id is None


async def test_long_task_without_llm_uses_local_split_prompt(
    db_session: Session, user: User
) -> None:
    providers.set_llm_override(UnavailableLLM())
    raw = "马上开始一个半小时的模拟测试"
    reply = await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 90, "start_in_minutes": 0},
            raw=raw,
        ),
        user,
        command=raw,
    )

    assert reply == "这个任务比较长，要不要试试番茄专注呀？"
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.name == "模拟测试"
    assert task.status == STATUS_PENDING
    assert running_for_task(db_session, task.id) is None

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "确认", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，用番茄专注来做，模拟测试开始啦，倒计时已经走起来啦"
    db_session.refresh(task)
    assert task.status == STATUS_IN_PROGRESS
    assert task.execution_mode == EXECUTION_POMODORO
    countdown = running_for_task(db_session, task.id)
    assert countdown is not None
    assert countdown.pomodoro_session_id is not None


async def test_long_task_split_confirmation_enables_pomodoro(
    db_session: Session, user: User
) -> None:
    providers.set_llm_override(SplitLLM())
    reply = await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 60}, raw="写作业六十分钟"),
        user,
        command="写作业六十分钟",
    )

    assert reply == "这个任务比较长，要不要试试番茄专注呀？"
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.execution_mode == EXECUTION_STANDARD

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "确认", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，那我们用番茄专注来做啦"
    db_session.refresh(task)
    assert task.execution_mode == EXECUTION_POMODORO

    start_reply = await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )
    assert start_reply == "好，倒计时开始啦"
    countdown = running_for_task(db_session, task.id)
    assert countdown is not None
    assert countdown.pomodoro_session_id is not None
    assert countdown.phase == PHASE_FOCUS


async def test_confirm_start_executes(db_session: Session, user: User) -> None:
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 20}, raw="背书二十分钟"),
        user,
        command="背书二十分钟",
    )

    reply = await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )

    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_IN_PROGRESS
    assert reply == "好，倒计时开始啦"


async def test_confirm_start_ignores_future_task(db_session: Session, user: User) -> None:
    await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 20, "start_in_minutes": 60},
            raw="一小时后背书二十分钟",
        ),
        user,
        command="一小时后背书二十分钟",
    )

    reply = await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )

    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_PENDING
    assert reply == "现在没有要开始的任务哦"


async def test_confirm_start_prefers_due_task_over_future_task(
    db_session: Session, user: User
) -> None:
    await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 20, "start_in_minutes": 60},
            raw="一小时后背书二十分钟",
        ),
        user,
        command="一小时后背书二十分钟",
    )
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 15}, raw="练琴十五分钟"),
        user,
        command="练琴十五分钟",
    )

    reply = await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )

    tasks = {
        task.name: task
        for task in db_session.execute(select(Task).where(Task.user_id == user.id)).scalars()
    }
    assert tasks["背书"].status == STATUS_PENDING
    assert tasks["练琴"].status == STATUS_IN_PROGRESS
    assert reply == "好，倒计时开始啦"


async def test_relative_task_start_is_not_shifted_by_api_normalization(
    monkeypatch: pytest.MonkeyPatch, db_session: Session, user: User
) -> None:
    monkeypatch.setattr(core_db, "_local_tz", lambda: ZoneInfo("Asia/Shanghai"))
    monkeypatch.setattr(executor_module, "utcnow", lambda: datetime(2026, 12, 2, 9, 38))

    await execute_intent(
        db_session,
        Intent(
            name="add_task",
            slots={"duration_minutes": 10, "start_in_minutes": 5},
            raw="五分钟后跳绳",
        ),
        user,
    )

    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.start_at == datetime(2026, 12, 2, 9, 43)


async def test_cancel_task_uses_reason_from_utterance(
    db_session: Session, user: User
) -> None:
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 20}, raw="背书二十分钟"),
        user,
        command="背书二十分钟",
    )
    await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )

    reply = await execute_intent(
        db_session,
        Intent(name="cancel_task", slots={"remark": "太累"}, raw="太累了，不做了"),
        user,
        command="太累了，不做了",
    )

    assert reply == "没关系，下次再一起努力。"
    assert not confirmer_module.confirmer.has_pending(user.id)
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_CANCELLED
    assert task.remark is not None and task.remark["answer"] == "太累"


async def test_early_complete_executes_and_settles_points(db_session: Session, user: User) -> None:
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 15}, raw="练琴十五分钟"),
        user,
        command="练琴十五分钟",
    )
    await execute_intent(db_session, Intent(name="confirm_start", slots={}, raw="开始"), user)

    reply = await execute_intent(
        db_session, Intent(name="complete_task", slots={}, raw="我完成了"), user
    )

    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_COMPLETED
    assert reply is not None and "15" in reply
    summary = get_points_summary(db_session, user_id=user.id)
    assert summary["recent_records"][0]["reason"] == REASON_TASK_EARLY_COMPLETE


async def test_time_query_replies_with_clock(db_session: Session, user: User) -> None:
    reply = await execute_intent(
        db_session, Intent(name="time_query", slots={}, raw="现在几点"), user
    )

    assert reply is not None and "点" in reply


async def test_time_query_uses_local_clock(
    monkeypatch: pytest.MonkeyPatch, db_session: Session, user: User
) -> None:
    monkeypatch.setattr(executor_module, "localnow", lambda: datetime(2026, 11, 9, 15, 26))

    reply = await execute_intent(
        db_session, Intent(name="time_query", slots={}, raw="现在几点"), user
    )

    assert reply == "现在是 15 点 26 分"


async def test_unknown_replies_fallback(db_session: Session, user: User) -> None:
    """FR-041：unknown 转 harness；云端不可用时给出儿童可读的失败提示。"""

    providers.set_llm_override(UnavailableLLM())
    reply = await execute_intent(db_session, Intent(name="unknown", slots={}, raw="外星语"), user)

    assert reply is not None and "暂时" in reply


async def test_confirm_start_without_task_replies_hint(db_session: Session, user: User) -> None:
    reply = await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user
    )

    assert reply == "现在没有要开始的任务哦"


async def test_cancel_task_asks_and_records_reason(db_session: Session, user: User) -> None:
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 20}, raw="背书二十分钟"),
        user,
        command="背书二十分钟",
    )
    await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )

    reply = await execute_intent(
        db_session, Intent(name="cancel_task", slots={}, raw="不做了"), user, command="不做了"
    )
    assert reply == "没关系，下次再一起努力。为什么不想做这个任务呀？"

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "太累了", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，我记下来啦"

    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    assert task.status == STATUS_CANCELLED
    assert task.remark is not None
    assert task.remark["answer"] == "太累了"


async def test_reschedule_accepts_relative_minutes_slot(
    monkeypatch: pytest.MonkeyPatch, db_session: Session, user: User
) -> None:
    task = create_task(db_session, user_id=user.id, name="背书", duration_minutes=20)
    transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    db_session.commit()
    monkeypatch.setattr(executor_module, "utcnow", lambda: datetime(2026, 12, 3, 1, 0))

    reply = await execute_intent(
        db_session,
        Intent(
            name="reschedule_task",
            slots={"start_in_minutes": 60},
            raw="晚点再做 一小时后",
        ),
        user,
        command="晚点再做 一小时后",
    )

    assert reply is not None and "改期" in reply
    new_task = db_session.execute(
        select(Task).where(Task.user_id == user.id, Task.status == STATUS_PENDING)
    ).scalar_one()
    assert new_task.start_at == datetime(2026, 12, 3, 2, 0)


async def test_reschedule_reason_saved_on_original_task(db_session: Session, user: User) -> None:
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 20}, raw="背书二十分钟"),
        user,
        command="背书二十分钟",
    )
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    db_session.commit()

    reply = await execute_intent(
        db_session,
        Intent(name="reschedule_task", slots={}, raw="明天九点改期"),
        user,
        command="明天九点改期",
    )
    assert reply == "好呀，任务已经改期啦。想换个时间呀，为什么现在不开始呢？"

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "明天没空", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，我记下来啦"
    db_session.refresh(task)
    assert task.remark is not None
    assert task.remark["answer"] == "明天没空"


async def test_extend_reason_saved_on_original_task(db_session: Session, user: User) -> None:
    await execute_intent(
        db_session,
        Intent(name="add_task", slots={"duration_minutes": 20}, raw="背书二十分钟"),
        user,
        command="背书二十分钟",
    )
    await execute_intent(
        db_session, Intent(name="confirm_start", slots={}, raw="开始"), user, command="开始"
    )
    task = db_session.execute(select(Task).where(Task.user_id == user.id)).scalar_one()
    transition_task(task, STATUS_TIME_ENDED)
    db_session.commit()

    reply = await execute_intent(
        db_session,
        Intent(name="extend_task", slots={"duration_minutes": 10}, raw="再延长十分钟"),
        user,
        command="再延长十分钟",
    )
    assert reply == "好，再延长 10 分钟，倒计时开始啦。还想多做一会儿呀，是什么原因呢？"

    answer_reply, handled = await confirmer_module.confirmer.resolve(
        user.id, "还想再练一会儿", context=db_session
    )
    assert handled is True
    assert answer_reply == "好，我记下来啦"
    db_session.refresh(task)
    assert task.remark is not None
    assert task.remark["answer"] == "还想再练一会儿"


async def test_stop_and_snooze_ringing_alarm(
    db_session: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    published: list[tuple[str, dict[str, object], str | None]] = []

    async def record(event_type: str, payload: dict[str, object], user_id: str | None) -> None:
        published.append((event_type, payload, user_id))

    monkeypatch.setattr(executor_module, "publish", record)

    alarm = alarm_service.create_alarm(
        db_session, user_id=user.id, trigger_time=time(7, 0), repeat_rule=REPEAT_ONCE
    )
    runtime_state.set_ringing_alarm(user.id, alarm.id)

    snooze_reply = await execute_intent(
        db_session, Intent(name="snooze_alarm", slots={"duration_minutes": 5}, raw="过五分钟"), user
    )
    assert snooze_reply is not None and "5 分钟" in snooze_reply
    assert runtime_state.get_ringing_alarm(user.id) is None
    assert ("alarm_cleared", {"alarm_id": alarm.id}, user.id) in published
    db_session.refresh(alarm)
    assert alarm.next_trigger_at is not None

    runtime_state.set_ringing_alarm(user.id, alarm.id)
    stop_reply = await execute_intent(
        db_session, Intent(name="stop_alarm", slots={}, raw="关掉闹钟"), user
    )
    assert stop_reply is not None and "关掉" in stop_reply
    assert runtime_state.get_ringing_alarm(user.id) is None
    assert published.count(("alarm_cleared", {"alarm_id": alarm.id}, user.id)) == 2


async def test_delete_alarm_requires_confirmation(db_session: Session, user: User) -> None:
    confirmer_module.confirmer._pending.clear()
    alarm = alarm_service.create_alarm(
        db_session, user_id=user.id, trigger_time=time(7, 30), repeat_rule=REPEAT_ONCE
    )

    question = await execute_intent(
        db_session,
        Intent(name="delete_alarm", slots={"at": "07:30:00"}, raw="删除七点半的闹钟"),
        user,
    )
    assert question is not None and "确认删除" in question
    assert db_session.get(Alarm, alarm.id) is not None

    reply, handled = await confirmer_module.confirmer.resolve(user.id, "确认")
    confirmer_module.confirmer._pending.clear()
    assert handled is True
    assert reply is not None and "删掉" in reply
    assert db_session.get(Alarm, alarm.id) is None


async def test_duplicate_alarm_voice_reply(db_session: Session, user: User) -> None:
    intent = Intent(name="set_alarm", slots={"at": "07:00:00"}, raw="每天早上七点设闹钟")

    first_reply = await execute_intent(db_session, intent, user, command=intent.raw)
    second_reply = await execute_intent(db_session, intent, user, command=intent.raw)

    assert first_reply == "好，闹钟设好啦"
    assert second_reply == "这个闹钟已经设过啦"
