"""单元测试：宠物状态机迁移与打断确认超时（T043）。"""

import pytest

from app.services.interrupt import (
    DEFAULT_TIMEOUT_SECONDS,
    InterruptCoordinator,
    InterruptStatus,
)
from app.services.pet_state import (
    InvalidPetTransition,
    PetStateService,
    allowed_transitions,
)
from app.services.runtime_state import runtime_state


class RecordingBroadcaster:
    """记录广播事件，便于断言状态序列。"""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, object], str | None]] = []

    async def __call__(
        self, event_type: str, payload: dict[str, object], user_id: str | None = None
    ) -> None:
        self.events.append((event_type, payload, user_id))


class RecordingTts:
    def __init__(self) -> None:
        self.spoken: list[str] = []

    async def speak(self, text: str, *, phase: str = "speaking") -> None:
        self.spoken.append(text)

    def pause(self) -> None:
        pass

    def resume(self) -> None:
        pass

    def interrupt(self) -> None:
        pass


@pytest.fixture()
def broadcaster() -> RecordingBroadcaster:
    return RecordingBroadcaster()


@pytest.fixture()
def service(broadcaster: RecordingBroadcaster) -> PetStateService:
    return PetStateService(broadcaster=broadcaster)


async def test_full_wake_cycle_transitions(
    service: PetStateService, broadcaster: RecordingBroadcaster
) -> None:
    for state in ("listening", "thinking", "speaking", "idle"):
        await service.transition("u1", state)

    states = [payload["state"] for _, payload, _ in broadcaster.events]
    assert states == ["listening", "thinking", "speaking", "idle"]
    assert all(user_id == "u1" for _, _, user_id in broadcaster.events)
    assert runtime_state.get_pet_state("u1") == "idle"


async def test_every_state_can_reach_idle(service: PetStateService) -> None:
    for state in ("listening", "thinking", "speaking", "happy", "sad"):
        runtime_state.set_pet_state("u1", state)
        await service.transition("u1", "idle")

    assert runtime_state.get_pet_state("u1") == "idle"


async def test_illegal_transition_rejected(
    service: PetStateService, broadcaster: RecordingBroadcaster
) -> None:
    with pytest.raises(InvalidPetTransition):
        await service.transition("u1", "speaking")

    assert broadcaster.events == []
    assert runtime_state.get_pet_state("u1") == "idle"
    assert "speaking" not in allowed_transitions("idle")


async def test_same_state_is_noop(
    service: PetStateService, broadcaster: RecordingBroadcaster
) -> None:
    assert await service.transition("u1", "idle") == "idle"
    assert broadcaster.events == []


async def test_context_is_forwarded(
    service: PetStateService, broadcaster: RecordingBroadcaster
) -> None:
    await service.transition("u1", "listening")
    await service.transition("u1", "thinking", {"intent": "greeting"})

    _, payload, _ = broadcaster.events[-1]
    assert payload["context"] == {"intent": "greeting"}


async def test_broadcast_voice_speaks_transition_text(
    broadcaster: RecordingBroadcaster,
) -> None:
    tts = RecordingTts()
    service = PetStateService(broadcaster=broadcaster, tts=tts)

    await service.broadcast_voice("u1", "listening", "我在听")
    await service.broadcast_voice("u1", "thinking", "我想一想…")
    await service.broadcast_voice("u1", "speaking", "你好呀")
    await service.broadcast_voice("u1", "speaking", "   ")
    await service.broadcast_voice(None, "speaking", "一个一个来")

    assert tts.spoken == ["我在听", "我想一想…", "你好呀", "一个一个来"]
    assert len(broadcaster.events) == 5


async def test_prompt_broadcast_uses_prompt_player(
    broadcaster: RecordingBroadcaster,
) -> None:
    main, prompt = RecordingTts(), RecordingTts()
    service = PetStateService(broadcaster=broadcaster, tts=main, prompt_tts=prompt)

    await service.broadcast_voice("u1", "speaking", "普通播报")
    await service.broadcast_voice("u1", "speaking", "打断提示", prompt=True)

    assert main.spoken == ["普通播报"]
    assert prompt.spoken == ["打断提示"]


async def test_set_tts_replaces_player(
    broadcaster: RecordingBroadcaster,
) -> None:
    service = PetStateService(broadcaster=broadcaster)
    first, second = RecordingTts(), RecordingTts()
    service.set_tts(first)
    await service.broadcast_voice("u1", "speaking", "第一次")
    service.set_tts(second)
    await service.broadcast_voice("u1", "speaking", "第二次")

    assert first.spoken == ["第一次"]
    assert second.spoken == ["第二次"]


def test_interrupt_default_timeout_is_five_seconds() -> None:
    assert DEFAULT_TIMEOUT_SECONDS == 5.0


class FakeClock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value


def test_interrupt_pending_then_timeout_continues_playback() -> None:
    clock = FakeClock()
    coordinator = InterruptCoordinator(clock=clock)

    question = coordinator.request("u1")
    assert "打断" in question
    assert coordinator.status("u1") is InterruptStatus.PENDING

    clock.value += 4.9
    assert coordinator.poll("u1") is InterruptStatus.PENDING

    clock.value += 0.1
    assert coordinator.poll("u1") is InterruptStatus.CONTINUE
    assert coordinator.status("u1") is InterruptStatus.IDLE


def test_interrupt_confirm_stops_playback() -> None:
    coordinator = InterruptCoordinator(clock=FakeClock())
    coordinator.request("u1")

    assert coordinator.confirm("u1") is InterruptStatus.INTERRUPTED
    assert coordinator.status("u1") is InterruptStatus.IDLE


def test_interrupt_decline_keeps_playback() -> None:
    coordinator = InterruptCoordinator(clock=FakeClock())
    coordinator.request("u1")

    assert coordinator.decline("u1") is InterruptStatus.CONTINUE
    assert coordinator.status("u1") is InterruptStatus.IDLE


def test_interrupt_is_per_user() -> None:
    clock = FakeClock()
    coordinator = InterruptCoordinator(clock=clock)
    coordinator.request("u1")

    assert coordinator.status("u2") is InterruptStatus.IDLE
    clock.value += 10
    assert coordinator.poll("u2") is InterruptStatus.IDLE
