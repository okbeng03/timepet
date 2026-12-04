"""集成测试：唤醒→状态→问候、双用户识别、非唤醒词与打断确认（T045）。"""

import asyncio
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.api import tasks as task_endpoints
from app.harness import providers
from app.models.base import utcnow
from app.models.conversation_turn import ROLE_ASSISTANT, ROLE_USER, SOURCE_FOLLOW_UP
from app.models.task import Task
from app.models.wake_attempt import WakeAttempt
from app.services import tasks as task_service
from app.services.conversation import append_turn, recent_turns, resolve_conversation
from app.services.interrupt import InterruptCoordinator, InterruptStatus
from app.services.pet_state import PetStateService
from app.services.runtime_state import runtime_state
from app.services.users import create_user
from app.voice import pipeline as pipeline_module
from app.voice.confirmer import Confirmer, action_prompt
from app.voice.pipeline import WakeFlow
from app.voice.slot_filler import SlotFiller


class RecordingBroadcaster:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any], str | None]] = []

    async def __call__(
        self, event_type: str, payload: dict[str, Any], user_id: str | None = None
    ) -> None:
        self.events.append((event_type, payload, user_id))

    def states(self, user_id: str) -> list[str]:
        return [
            str(payload["state"])
            for event_type, payload, owner in self.events
            if event_type == "pet_state" and owner == user_id
        ]

    def texts(self, user_id: str) -> list[str]:
        return [
            str(payload.get("text", ""))
            for event_type, payload, owner in self.events
            if event_type == "voice_text" and owner == user_id
        ]

    def all_texts(self) -> list[str]:
        return [
            str(payload.get("text", ""))
            for event_type, payload, _ in self.events
            if event_type == "voice_text"
        ]


class RecordingTts:
    """即时播报替身；记录文本与暂停/中断调用。"""

    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.paused = 0
        self.resumed = 0
        self.interrupted = 0

    async def speak(self, text: str, *, phase: str = "speaking") -> None:
        self.spoken.append(text)

    def pause(self) -> None:
        self.paused += 1

    def resume(self) -> None:
        self.resumed += 1

    def interrupt(self) -> None:
        self.interrupted += 1


class BlockingTts(RecordingTts):
    """播报阻塞替身：模拟长回答期间收到打断请求。"""

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.released = asyncio.Event()

    async def speak(self, text: str, *, phase: str = "speaking") -> None:
        self.spoken.append(text)
        if phase != "speaking":
            return
        self.started.set()
        await self.released.wait()

    def interrupt(self) -> None:
        super().interrupt()
        self.released.set()


class FakeClock:
    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value


@pytest.fixture()
def setup(db_session: Session, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    first = create_user(db_session, name="小美", wake_word="小卡小卡")
    second = create_user(db_session, name="小刚", wake_word="皮皮鲁")
    monkeypatch.setattr(pipeline_module, "slot_filler", SlotFiller())
    monkeypatch.setattr(pipeline_module, "confirmer", Confirmer())
    broadcaster = RecordingBroadcaster()
    state = PetStateService(broadcaster=broadcaster)
    tts = RecordingTts()
    flow = WakeFlow(db_session, state=state, tts=tts, broadcaster=broadcaster)
    return first, second, broadcaster, tts, flow


async def test_wake_a_enters_listening_within_two_seconds(setup) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    result = await flow.handle("小卡小卡，现在几点")

    assert result.status == "success"
    assert result.user_id == first.id
    assert broadcaster.states(first.id)[:3] == ["listening", "thinking", "speaking"]
    assert "我想一想…" in broadcaster.texts(first.id)
    assert result.listening_latency_ms <= 2000
    assert "我想一想…" in tts.spoken
    assert any("现在" in text for text in tts.spoken)
    assert runtime_state.active_user_id == first.id


async def test_complete_task_from_voice_keeps_state_machine_valid(
    setup, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup
    monkeypatch.setattr(task_endpoints, "pet_state_service", flow.state)
    task = task_service.create_task(
        db_session, user_id=first.id, name="背书", duration_minutes=10
    )
    task_service.confirm_start(db_session, task.id)

    result = await flow.handle("小卡小卡，我完成了")

    assert result.status == "success"
    assert any("太棒啦" in text for text in tts.spoken)
    assert "happy" in broadcaster.states(first.id)
    assert broadcaster.states(first.id)[-1] == "idle"


async def test_wake_only_says_listening(setup) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    result = await flow.handle("小卡小卡")

    assert result.status == "success"
    assert [text for text in broadcaster.texts(first.id) if text] == ["我在听"]
    assert broadcaster.states(first.id) == ["listening", "idle"]
    assert tts.spoken == ["我在听"]


async def test_greeting_replies_with_child_name(setup) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    result = await flow.handle("小卡小卡，你好呀")

    assert result.status == "success"
    assert result.user_id == first.id
    assert broadcaster.states(first.id)[:3] == ["listening", "thinking", "speaking"]
    texts = broadcaster.texts(first.id)
    assert "我想一想…" not in texts
    replies = [text for text in texts if first.name in text]
    assert len(replies) == 1
    assert tts.spoken == replies


async def test_follow_up_after_executed_intent_routes_new_intent(
    setup,
) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    await flow.handle("小卡小卡，你好呀")
    assert runtime_state.active_window_seconds == 60

    result = await flow.handle("现在几点了")

    assert result.status == "success"
    assert result.user_id == first.id
    assert any("现在" in text for text in tts.spoken)
    assert broadcaster.states(first.id)[-1] == "idle"


async def test_action_without_wake_word_after_wake(setup) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    await flow.handle("小卡小卡")
    assert runtime_state.awaiting_command
    assert runtime_state.active_window_seconds == 300

    result = await flow.handle("现在几点")

    assert result.status == "success"
    assert result.user_id == first.id
    assert "我想一想…" in broadcaster.texts(first.id)
    assert any("现在" in text for text in tts.spoken)
    assert runtime_state.awaiting_command
    assert runtime_state.active_window_seconds == 60

    runtime_state.active_user_at = (runtime_state.active_user_at or 0) - 61
    ignored = await flow.handle("今天天气真不错")
    assert ignored.status == "no_match"
    assert "我没有听懂" in tts.spoken


async def test_wake_b_loads_b_data(setup) -> None:  # type: ignore[no-untyped-def]
    _, second, broadcaster, tts, flow = setup

    result = await flow.handle("皮皮鲁，现在几点")

    assert result.user_id == second.id
    assert runtime_state.active_user_id == second.id
    assert "我想一想…" in broadcaster.texts(second.id)
    assert broadcaster.states(second.id)[0] == "listening"


async def test_wake_search_uses_harness_search_scene(
    setup, monkeypatch: pytest.MonkeyPatch  # type: ignore[no-untyped-def]
) -> None:
    first, _, broadcaster, tts, flow = setup
    monkeypatch.setattr("app.harness.pipeline.settings.location_city", "")
    queries: list[str] = []

    class StubSearch:
        async def search(self, query: str, **kwargs: object) -> list[dict[str, str]]:
            queries.append(query)
            return [{"title": "天气", "url": "https://www.gov.cn/weather", "snippet": "晴"}]

    class StubLLM:
        async def complete(self, prompt: str, **kwargs: object) -> str:
            return "今天是晴天"

    providers.set_search_override(StubSearch())
    providers.set_llm_override(StubLLM())
    try:
        result = await flow.handle("小卡小卡，今天天气怎么样")
    finally:
        providers.set_search_override(None)
        providers.set_llm_override(None)

    assert result.status == "success"
    assert queries == ["今天天气怎么样"]
    assert any("我去查了一下" in text for text in broadcaster.texts(first.id))
    assert any("我去查了一下" in text for text in tts.spoken)


async def test_follow_up_without_wake_word_fills_slot(
    setup, db_session: Session
) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    await flow.handle("小卡小卡，帮我建个语文作业任务")
    assert any("做多久" in text for text in broadcaster.texts(first.id))

    result = await flow.handle("三十分钟")

    assert result.status == "success"
    assert result.user_id == first.id
    assert db_session.query(Task).count() == 1
    assert any("任务" in text for text in broadcaster.texts(first.id))
    assert tts.spoken


async def test_relative_start_task_confirmation(
    setup, db_session: Session
) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    await flow.handle("小卡小卡")
    await flow.handle("5分钟后写作业")
    result = await flow.handle("三十分钟")

    assert result.status == "success"
    task = db_session.query(Task).one()
    assert task.name == "写作业"
    assert task.duration_minutes == 30
    assert 200 <= (task.start_at - utcnow()).total_seconds() <= 400

    confirms = [text for text in broadcaster.texts(first.id) if "好呀" in text]
    assert len(confirms) == 1
    assert "5 分钟后写作业" in confirms[0]
    assert "准备好了吗" not in confirms[0]
    assert tts.spoken[-1] == confirms[0]


async def test_confirmation_without_wake_word_executes_action(
    setup,
) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup
    executed: list[bool] = []

    async def do_delete() -> str:
        executed.append(True)
        return "好，闹钟已经删掉啦"

    await flow.handle("小卡小卡")
    pipeline_module.confirmer.begin(
        first.id, action_prompt("删除", "07:00 的闹钟"), do_delete
    )

    result = await flow.handle("好的")

    assert result.status == "success"
    assert executed == [True]
    assert "好，闹钟已经删掉啦" in broadcaster.texts(first.id)
    assert "我在听" in tts.spoken
    assert tts.spoken[-1] == "好，闹钟已经删掉啦"


async def test_wake_word_followup_uses_conversation_history(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """“卡皮，好的”应带上上一轮 LLM 提问作为上下文，而不是当新命令。"""

    user = create_user(db_session, name="小卡", wake_word="卡皮")
    monkeypatch.setattr(pipeline_module, "slot_filler", SlotFiller())
    monkeypatch.setattr(pipeline_module, "confirmer", Confirmer())
    broadcaster = RecordingBroadcaster()
    state = PetStateService(broadcaster=broadcaster)
    tts = RecordingTts()
    flow = WakeFlow(db_session, state=state, tts=tts, broadcaster=broadcaster)

    await flow.handle("卡皮")
    conversation = resolve_conversation(db_session, user.id, "chat")
    append_turn(
        db_session,
        conversation,
        user_id=user.id,
        role=ROLE_ASSISTANT,
        text="巴黎是法国首都。需要我给你讲埃菲尔铁塔的故事吗？",
        source=SOURCE_FOLLOW_UP,
    )

    prompts: list[str] = []

    class CapturingLLM:
        def stream(self, prompt: str, **kwargs: object):  # type: ignore[no-untyped-def]
            async def generate():
                prompts.append(prompt)
                yield "好呀。"
                yield "我们讲埃菲尔铁塔吧。"

            return generate()

        async def complete(self, prompt: str, **kwargs: object) -> str:
            raise AssertionError("续接应使用 stream")

    providers.set_llm_override(CapturingLLM())
    result = await flow.handle("卡皮，好的")

    assert result.status == "success"
    assert prompts and "埃菲尔铁塔" in prompts[0]
    assert "埃菲尔铁塔" in "".join(tts.spoken)
    turns = recent_turns(db_session, conversation.id)
    assert any(turn.role == ROLE_USER and "好的" in turn.text for turn in turns)
    assert any(turn.role == ROLE_ASSISTANT and "埃菲尔铁塔" in turn.text for turn in turns)


async def test_non_wake_word_keeps_idle(setup) -> None:  # type: ignore[no-untyped-def]
    first, _, broadcaster, tts, flow = setup

    result = await flow.handle("今天天气真不错")

    assert result.status == "no_match"
    assert result.user_id is None
    assert [event[0] for event in broadcaster.events] == ["voice_text"]
    assert tts.spoken == ["我没有听懂"]
    assert runtime_state.get_pet_state(first.id) == "idle"


async def test_concurrent_wake_words_are_rejected(setup) -> None:  # type: ignore[no-untyped-def]
    first, second, broadcaster, tts, flow = setup

    result = await flow.handle("小卡小卡 皮皮鲁")

    assert result.status == "ambiguous"
    assert result.user_id is None
    assert runtime_state.active_user_id is None
    assert tts.spoken == ["一个一个来，我们一个一个说好吗？"]
    assert runtime_state.get_pet_state(first.id) == "idle"
    assert runtime_state.get_pet_state(second.id) == "idle"
    assert any("一个一个来" in text for text in broadcaster.all_texts())


async def test_wake_attempts_are_recorded(db_session: Session, setup) -> None:  # type: ignore[no-untyped-def]
    _, _, _, _, flow = setup

    await flow.handle("小卡小卡")
    runtime_state.clear_awaiting_command()
    await flow.handle("今天天气真不错")
    await flow.handle("小卡小卡 皮皮鲁")

    outcomes = [attempt.outcome for attempt in db_session.query(WakeAttempt).all()]
    assert outcomes == ["success", "no_match", "ambiguous"]


async def test_interrupt_during_speaking_requires_confirmation(db_session: Session) -> None:
    first = create_user(db_session, name="小美", wake_word="小卡小卡")
    broadcaster = RecordingBroadcaster()
    tts = BlockingTts()
    state = PetStateService(broadcaster=broadcaster, tts=tts, prompt_tts=RecordingTts())
    flow = WakeFlow(db_session, state=state, tts=tts, broadcaster=broadcaster)

    task = asyncio.create_task(flow.handle("小卡小卡，现在几点"))
    await tts.started.wait()
    assert broadcaster.states(first.id)[-1] == "speaking"

    question = await flow.request_interrupt(first.id)

    assert "打断" in question
    assert flow.interrupt_status(first.id) is InterruptStatus.PENDING
    assert tts.paused == 1
    assert broadcaster.states(first.id)[-1] == "speaking"

    status = await flow.resolve_interrupt(first.id, confirmed=True)
    await task

    assert status is InterruptStatus.INTERRUPTED
    assert tts.interrupted == 1
    assert broadcaster.states(first.id)[-1] == "listening"


async def test_interrupt_declined_keeps_speaking(db_session: Session) -> None:
    first = create_user(db_session, name="小美", wake_word="小卡小卡")
    broadcaster = RecordingBroadcaster()
    tts = BlockingTts()
    state = PetStateService(broadcaster=broadcaster, tts=tts, prompt_tts=RecordingTts())
    flow = WakeFlow(db_session, state=state, tts=tts, broadcaster=broadcaster)

    task = asyncio.create_task(flow.handle("小卡小卡，现在几点"))
    await tts.started.wait()
    await flow.request_interrupt(first.id)

    assert await flow.resolve_interrupt(first.id, confirmed=False) is InterruptStatus.CONTINUE
    assert tts.resumed == 1
    tts.released.set()
    await task
    assert broadcaster.states(first.id)[-1] == "idle"


async def test_interrupt_timeout_keeps_speaking(db_session: Session) -> None:
    first = create_user(db_session, name="小美", wake_word="小卡小卡")
    broadcaster = RecordingBroadcaster()
    tts = BlockingTts()
    state = PetStateService(broadcaster=broadcaster, tts=tts, prompt_tts=RecordingTts())
    clock = FakeClock()
    flow = WakeFlow(
        db_session,
        state=state,
        tts=tts,
        broadcaster=broadcaster,
        interrupt=InterruptCoordinator(clock=clock),
    )

    task = asyncio.create_task(flow.handle("小卡小卡，现在几点"))
    await tts.started.wait()
    await flow.request_interrupt(first.id)
    clock.value += 4.9
    assert await flow.tick_interrupt(first.id) is InterruptStatus.PENDING

    clock.value += 0.1
    assert await flow.tick_interrupt(first.id) is InterruptStatus.CONTINUE
    assert tts.resumed == 1
    assert broadcaster.states(first.id)[-1] == "speaking"

    tts.released.set()
    await task
    assert broadcaster.states(first.id)[-1] == "idle"
