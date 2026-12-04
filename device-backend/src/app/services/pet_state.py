"""宠物状态机服务：六态迁移校验 + WS 广播（FR-004）。"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, cast

from app.services.runtime_state import PET_STATE_IDLE, PetState, runtime_state
from app.tts.piper_engine import SpeechPlayer, voice_user_id
from app.ws.hub import hub

logger = logging.getLogger(__name__)

PET_STATES: tuple[PetState, ...] = (
    "idle",
    "listening",
    "thinking",
    "speaking",
    "happy",
    "sad",
)

ALLOWED_TRANSITIONS: dict[PetState, frozenset[PetState]] = {
    "idle": frozenset({"listening", "happy"}),
    "listening": frozenset({"thinking", "happy", "sad", "idle"}),
    # thinking → happy：任务完成等业务动作在意图执行期间触发情绪反馈
    "thinking": frozenset({"speaking", "happy", "sad", "idle"}),
    # speaking → listening 仅用于打断确认后终止播报（FR-035）
    "speaking": frozenset({"idle", "listening", "happy", "sad"}),
    # happy/sad 之后仍需播报结果文案，再回到 idle
    "happy": frozenset({"idle", "speaking"}),
    "sad": frozenset({"idle", "speaking"}),
}

Broadcaster = Callable[[str, dict[str, Any], str | None], Awaitable[None]]

# 带文本的过渡提示也要发声；idle/asr_partial 仅用于界面展示。
SPEAKABLE_PHASES: frozenset[str] = frozenset({"speaking", "listening", "thinking"})


class InvalidPetTransition(ValueError):
    """非法状态迁移：暴露给调用方修正时序，不推送给前端。"""


def allowed_transitions(state: str) -> frozenset[str]:
    """返回某状态允许到达的下一状态集合。"""

    try:
        return frozenset(ALLOWED_TRANSITIONS[state])  # type: ignore[index]
    except KeyError:
        return frozenset()


async def default_broadcaster(
    event_type: str, payload: dict[str, Any], user_id: str | None
) -> None:
    """默认广播出口：事件类型由各服务保证合法。"""

    await hub.broadcast(event_type, payload, user_id)  # type: ignore[arg-type] 


class PetStateService:
    """校验迁移 → 写入运行时状态 → 广播 `pet_state` / `voice_text` 并统一播报。"""

    def __init__(
        self,
        broadcaster: Broadcaster | None = None,
        tts: SpeechPlayer | None = None,
        prompt_tts: SpeechPlayer | None = None,
    ) -> None:
        self._broadcast: Broadcaster = broadcaster or default_broadcaster
        self.tts = tts
        # 打断确认等提示要在主播报暂停时发声，使用独立播放器避免互相阻塞。
        self.prompt_tts = prompt_tts

    def set_tts(
        self,
        tts: SpeechPlayer | None,
        *,
        prompt_tts: SpeechPlayer | None = None,
    ) -> None:
        self.tts = tts
        if prompt_tts is not None:
            self.prompt_tts = prompt_tts

    async def transition(
        self,
        user_id: str,
        target: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        current = runtime_state.get_pet_state(user_id)
        if target == current:
            return current
        if target not in PET_STATES:
            raise InvalidPetTransition(f"未知状态：{target}")
        if target not in allowed_transitions(current):
            raise InvalidPetTransition(f"不允许 {current} → {target}")

        runtime_state.set_pet_state(user_id, target) 
        await self._broadcast(
            "pet_state",
            {"state": target, "context": context or {}},
            user_id,
        )
        return target

    async def reset(self, user_id: str) -> str:
        """回到待机；未知/已待机用户静默处理。"""

        if runtime_state.get_pet_state(user_id) == PET_STATE_IDLE:
            return PET_STATE_IDLE
        return await self.transition(user_id, PET_STATE_IDLE)

    async def broadcast_voice(
        self,
        user_id: str | None,
        phase: str,
        text: str | None = None,
        *,
        prompt: bool = False,
    ) -> None:
        """广播语音文本；speaking/listening/thinking 且带文本时走 TTS。"""

        payload: dict[str, Any] = {"phase": phase}
        if text is not None:
            payload["text"] = text
        await self._broadcast("voice_text", payload, user_id)
        if user_id is not None:
            runtime_state.set_voice(user_id, phase, text)
        if phase not in SPEAKABLE_PHASES or text is None or not text.strip():
            return
        player = self.prompt_tts if prompt and self.prompt_tts is not None else self.tts
        if player is not None:
            token = voice_user_id.set(user_id)
            try:
                await player.speak(text, phase=phase)
            finally:
                voice_user_id.reset(token)

    async def broadcast_voice_stream(
        self,
        user_id: str | None,
        phase: str,
        chunks: AsyncIterator[str],
        *,
        prompt: bool = False,
    ) -> None:
        """逐段展示并播报文本；片段耗尽后才算播报结束。"""

        player = self.prompt_tts if prompt and self.prompt_tts is not None else self.tts
        if user_id is not None:
            await self._broadcast("voice_text", {"phase": phase, "text": ""}, user_id)
            runtime_state.set_voice(user_id, phase, "")
        if phase not in SPEAKABLE_PHASES or player is None:
            async for _ in chunks:
                pass
            return

        async def displayed() -> AsyncIterator[str]:
            full = ""
            async for chunk in chunks:
                if not chunk:
                    continue
                full += chunk
                if user_id is not None:
                    await self._broadcast(
                        "voice_text", {"phase": phase, "text": chunk, "append": True}, user_id
                    )
                    runtime_state.set_voice(user_id, phase, full)
                yield chunk

        token = voice_user_id.set(user_id) if user_id is not None else None
        try:
            stream_factory = getattr(player, "speak_stream", None)
            if callable(stream_factory):
                await cast(Awaitable[None], stream_factory(displayed(), phase=phase))
            else:
                parts = [part async for part in displayed()]
                if parts:
                    await player.speak("".join(parts), phase=phase)
        finally:
            if token is not None:
                voice_user_id.reset(token)


pet_state_service = PetStateService()
