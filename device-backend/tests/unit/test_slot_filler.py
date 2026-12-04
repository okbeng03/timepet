"""单元测试：语音槽位补全（FR-040）。"""

from datetime import UTC, datetime, timedelta

from app.services.runtime_state import runtime_state
from app.voice.intent import Intent
from app.voice.slot_filler import SlotFiller

T0 = datetime(2026, 11, 16, 8, 0, tzinfo=UTC)


def test_begin_returns_question_and_fill_completes_intent() -> None:
    filler = SlotFiller(now=lambda: T0)
    intent = Intent(name="add_task", slots={}, raw="帮我建一个语文作业任务")

    question = filler.begin("u1", intent)
    assert question is not None and "多久" in question
    assert filler.has_pending("u1")

    filled, follow_up = filler.fill("u1", "三十分钟")
    assert follow_up is None
    assert filled is not None
    assert filled.name == "add_task"
    assert filled.slots["duration_minutes"] == 30
    assert not filler.has_pending("u1")


def test_fill_asks_next_missing_slot() -> None:
    filler = SlotFiller(now=lambda: T0)
    filler.begin("u1", Intent(name="set_alarm", slots={}, raw="设个闹钟"))

    filled, follow_up = filler.fill("u1", "七点半")

    assert filled is not None
    assert filled.slots["at"] == "07:30:00"
    assert follow_up is None


def test_abandon_clears_pending() -> None:
    filler = SlotFiller(now=lambda: T0)
    filler.begin("u1", Intent(name="add_task", slots={}, raw="建个任务"))

    filled, reply = filler.fill("u1", "算了不做了")

    assert filled is None
    assert reply is not None and "先不弄" in reply
    assert not filler.has_pending("u1")


def test_timeout_clears_pending() -> None:
    now = T0
    filler = SlotFiller(now=lambda: now)
    filler.begin("u1", Intent(name="add_task", slots={}, raw="建个任务"))

    now = T0 + timedelta(minutes=6)
    filled, reply = filler.fill("u1", "三十分钟")

    assert filled is None
    assert reply is not None and "重新来" in reply
    assert not filler.has_pending("u1")


def test_reschedule_accepts_relative_time_and_clears_silence() -> None:
    filler = SlotFiller(now=lambda: T0)

    question = filler.begin(
        "u1", Intent(name="reschedule_task", slots={"remark": "没空"}, raw="现在没空，晚点再做")
    )
    assert question is not None and "改到什么时候" in question
    assert runtime_state.has_pending_interaction("u1")

    filled, follow_up = filler.fill("u1", "一小时后")

    assert follow_up is None
    assert filled is not None
    assert filled.slots["start_in_minutes"] == 60
    assert filled.slots["remark"] == "没空"
    assert not filler.has_pending("u1")
    assert not runtime_state.has_pending_interaction("u1")


def test_no_missing_slots_does_not_register() -> None:
    filler = SlotFiller(now=lambda: T0)

    question = filler.begin(
        "u1", Intent(name="add_task", slots={"duration_minutes": 20}, raw="背书二十分钟")
    )

    assert question is None
    assert not filler.has_pending("u1")
