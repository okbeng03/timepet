"""语音管线：音频采集 → Vosk 流式识别 → 唤醒判定 → 状态与问候（FR-001~FR-004）。

`WakeFlow` 可在无音频硬件环境下直接驱动（测试/调试）；`VoiceLoop` 负责真实采集。
"""

import array
import asyncio
import importlib
import json
import logging
import subprocess
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.common import HarnessDelta, HarnessDone, HarnessResult
from app.harness.pipeline import stream_harness
from app.harness.routing import route_unknown
from app.harness.safety import filter_text
from app.models.conversation import Conversation
from app.models.conversation_turn import (
    ROLE_ASSISTANT,
    ROLE_USER,
    SOURCE_FOLLOW_UP,
    SOURCE_WAKE,
)
from app.models.db import SessionLocal
from app.models.user import User
from app.models.wake_attempt import (
    CONTEXT_FOLLOW_UP,
    CONTEXT_PENDING_CONFIRM,
    CONTEXT_STANDBY,
)
from app.services.conversation import (
    active_conversation,
    append_turn,
    recent_turns,
    resolve_conversation,
)
from app.services.interrupt import InterruptCoordinator, InterruptStatus
from app.services.pet_state import (
    Broadcaster,
    PetStateService,
    default_broadcaster,
    pet_state_service,
)
from app.services.runtime_state import runtime_state
from app.services.users import list_users
from app.services.wake_attempt import record_attempt
from app.tts.piper_engine import SpeechPlayer
from app.voice.confirmer import confirmer
from app.voice.executor import execute_intent
from app.voice.intent import route
from app.voice.slot_filler import SESSION_WINDOW, slot_filler
from app.voice.wakeword import WakeWordDetector, nearest_wake_word

logger = logging.getLogger(__name__)

AMBIGUOUS_REPLY = "一个一个来，我们一个一个说好吗？"
NO_MATCH_REPLY = "我没有听懂"
LISTENING_REPLY = "我在听"
THINKING_REPLY = "我想一想…"
FOLLOW_UP_WINDOW_SECONDS = 60.0
_FOLLOW_UP_WORDS = (
    "好的", "好", "嗯", "对", "是的", "可以", "继续", "讲吧", "说说吧", "要", "来吧"
)


async def _stream_deltas(
    db: Session,
    user_id: str,
    session_id: str,
    capability: str,
    text: str,
    done: dict[str, HarnessResult],
    location: str | None = None,
) -> AsyncIterator[str]:
    """把 harness 增量转成播报流，并把结束结果交给调用方落库。"""

    async for event in stream_harness(
        db,
        user_id=user_id,
        session_id=session_id,
        capability=capability,
        text=text,
        location=location,
    ):
        if isinstance(event, HarnessDelta):
            yield event.text
        elif isinstance(event, HarnessDone):
            done["result"] = event.result


@dataclass(frozen=True)
class WakeFlowResult:
    """一次唤醒处理的结果与耗时打点。"""

    status: str
    matched_phrase: str
    latency_ms: float
    listening_latency_ms: float
    user_id: str | None = None


class WakeFlow:
    """唤醒流程编排：识别 → 状态机 → 问候播报，并落 WakeAttempt。"""

    def __init__(
        self,
        db: Session,
        *,
        state: PetStateService | None = None,
        tts: SpeechPlayer | None = None,
        broadcaster: Broadcaster | None = None,
        interrupt: InterruptCoordinator | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.db = db
        self.state = state or pet_state_service
        self.tts = tts
        if tts is not None:
            self.state.set_tts(tts)
        self.interrupt = interrupt or InterruptCoordinator()
        self._broadcast: Broadcaster = broadcaster or default_broadcaster
        self._clock = clock

    def _wake_context(self, users: list[User]) -> str:
        """判定本次语音是否处于待机期；连续对话/人在回路不计入唤醒统计。"""

        active_id = runtime_state.active_user_id
        if active_id is None:
            return CONTEXT_STANDBY
        if any(runtime_state.has_pending_interaction(user.id) for user in users):
            return CONTEXT_PENDING_CONFIRM
        if confirmer.has_pending(active_id) or slot_filler.has_pending(active_id):
            return CONTEXT_PENDING_CONFIRM
        if self._awaiting_command(active_id):
            return CONTEXT_PENDING_CONFIRM
        if active_conversation(self.db, active_id) is not None:
            return CONTEXT_FOLLOW_UP
        return CONTEXT_FOLLOW_UP

    async def handle(self, text: str, *, location: str | None = None) -> WakeFlowResult:
        start = self._clock()
        users = list_users(self.db)
        detection = WakeWordDetector(users).detect(text)
        context = self._wake_context(users)
        score, nearest = nearest_wake_word(text, [user.wake_word for user in users])

        if detection.outcome == "ambiguous":
            record_attempt(
                self.db,
                user_id=None,
                matched_phrase=detection.matched_phrase,
                utterance_text=text,
                outcome="ambiguous",
                context=context,
                similarity=score,
                nearest_wake_word=nearest,
                had_command=False,
            )
            # 并发唤醒不区分用户：前端按全局提示展示，也走统一播报入口。
            await self.state.broadcast_voice(None, "speaking", AMBIGUOUS_REPLY)
            return self._result("ambiguous", detection.matched_phrase, None, start)

        if detection.outcome == "no_match":
            attempt = record_attempt(
                self.db,
                user_id=None,
                matched_phrase=detection.matched_phrase,
                utterance_text=text,
                outcome="no_match",
                context=context,
                similarity=score,
                nearest_wake_word=nearest,
                had_command=False,
            )
            active_user_id = runtime_state.active_user_id
            if active_user_id is not None:
                active_user = next((item for item in users if item.id == active_user_id), None)
                if active_user is not None:
                    continued = await self._continue_session(
                        active_user, text, start, wake_attempt_id=attempt.id, location=location
                    )
                    if continued is not None:
                        return continued
                    if self._awaiting_command(active_user_id):
                        return await self._run_command(
                            active_user,
                            text,
                            start,
                            matched_phrase="",
                            wake_attempt_id=attempt.id,
                            location=location,
                        )
            # 没有匹配到唤醒词/用户时仍给一句反馈，避免沉默让人以为没听到。
            await self.state.broadcast_voice(None, "speaking", NO_MATCH_REPLY)
            return self._result("no_match", detection.matched_phrase, None, start)

        user = next(item for item in users if item.id == detection.user_id)
        attempt = record_attempt(
            self.db,
            user_id=user.id,
            matched_phrase=detection.matched_phrase,
            utterance_text=text,
            outcome="success",
            context=context,
            similarity=score,
            nearest_wake_word=nearest,
        )

        runtime_state.set_active_user(user.id)
        # 上一轮可能停在 happy/sad/speaking，先回待机再进入聆听
        if runtime_state.get_pet_state(user.id) != "idle":
            await self.state.reset(user.id)

        command = text.replace(detection.matched_phrase, "").strip("，,。 ")
        await self.state.transition(user.id, "listening", {"source": "wake_word"})
        listening_latency = (self._clock() - start) * 1000
        attempt.had_command = bool(command)
        attempt.latency_ms = int(listening_latency)
        self.db.commit()

        if not command:
            runtime_state.set_active_user(
                user.id,
                awaiting_command=True,
                window_seconds=SESSION_WINDOW.total_seconds(),
            )
            await self.state.broadcast_voice(user.id, "listening", LISTENING_REPLY)
            await self.state.transition(user.id, "idle", {"reason": "wake_only"})
            await self.state.broadcast_voice(user.id, "idle")
            return self._result(
                "success",
                detection.matched_phrase,
                user.id,
                start,
                listening_latency,
            )

        if await self._should_continue(user.id, command):
            continued = await self._continue_session(
                user,
                command,
                start,
                matched_phrase=detection.matched_phrase,
                wake_attempt_id=attempt.id,
                location=location,
            )
            if continued is not None:
                return continued

        return await self._run_command(
            user,
            command,
            start,
            matched_phrase=detection.matched_phrase,
            listening_latency=listening_latency,
            wake_attempt_id=attempt.id,
            location=location,
        )

    @staticmethod
    def _awaiting_command(user_id: str) -> bool:
        """会话窗口内允许无唤醒词后续命令；窗口时长由最近一次交互决定。"""

        if not runtime_state.awaiting_command or runtime_state.active_user_id != user_id:
            return False
        active_at = runtime_state.active_user_at
        if active_at is None:
            return False
        return time.monotonic() - active_at <= runtime_state.active_window_seconds

    async def _run_command(
        self,
        user: User,
        command: str,
        start: float,
        *,
        matched_phrase: str,
        listening_latency: float = 0.0,
        wake_attempt_id: str | None = None,
        location: str | None = None,
    ) -> WakeFlowResult:
        """执行一条命令：状态机 → 确认/补槽 → 意图执行 → 播报 → 落轮次。"""

        # REST 触发的情绪反馈可能停留在 happy/sad，先回待机再进入命令流程。
        if runtime_state.get_pet_state(user.id) in ("happy", "sad"):
            await self.state.reset(user.id)
        if runtime_state.get_pet_state(user.id) == "idle":
            await self.state.transition(user.id, "listening", {"source": "wake_word"})
        runtime_state.clear_awaiting_command()
        conversation = active_conversation(self.db, user.id) or resolve_conversation(
            self.db, user.id, "chat"
        )

        intent = route(command)
        await self.state.transition(user.id, "thinking", {"intent": intent.name})
        if intent.name != "greeting":
            await self.state.broadcast_voice(user.id, "thinking", THINKING_REPLY)

        confirm_reply, confirmed = await confirmer.resolve(user.id, command, context=self.db)
        action_reply: str | None = None
        capability: str | None = None
        harness_done: dict[str, HarnessResult] = {}
        if confirmed:
            action_reply = confirm_reply
        else:
            filled_intent, follow_up_reply = slot_filler.fill(user.id, command)
            if filled_intent is not None:
                action_reply = await execute_intent(
                    self.db, filled_intent, user, command=filled_intent.raw
                )
            elif follow_up_reply is not None:
                action_reply = follow_up_reply
            else:
                question = slot_filler.begin(user.id, intent)
                if question is not None:
                    action_reply = question
                elif intent.name == "unknown":
                    capability = route_unknown(command)
                else:
                    action_reply = await execute_intent(self.db, intent, user, command=command)

        speakable = runtime_state.get_pet_state(user.id) in ("thinking", "happy", "sad")
        harness_result = harness_done.get("result")
        if capability is not None:
            source = _stream_deltas(
                self.db, user.id, conversation.id, capability, command, harness_done, location
            )
            if speakable:
                await self.state.transition(user.id, "speaking", {"intent": intent.name})
                await self.state.broadcast_voice_stream(user.id, "speaking", source)
            else:
                async for _ in source:
                    pass
            harness_result = harness_done.get("result")
            action_reply = harness_result.text if harness_result is not None else None
        elif action_reply is not None and speakable:
            await self.state.transition(user.id, "speaking", {"intent": intent.name})
            await self.state.broadcast_voice(user.id, "speaking", action_reply)

        self._append_turns(
            conversation,
            user.id,
            command,
            intent=intent.name,
            capability=capability,
            slots=intent.slots,
            source=SOURCE_WAKE if matched_phrase else SOURCE_FOLLOW_UP,
            matched_phrase=matched_phrase or None,
            wake_attempt_id=wake_attempt_id,
            reply=action_reply,
            verdict=harness_result.verdict if harness_result is not None else None,
            failed=harness_result.failed if harness_result is not None else False,
            latency_ms=harness_result.latency_ms if harness_result is not None else 0,
            llm_record_id=harness_result.record_id if harness_result is not None else None,
        )

        # 播报结束回待机；若期间被打断确认则已回到 listening，保持不动。
        current_state = runtime_state.get_pet_state(user.id)
        if current_state in ("thinking", "speaking"):
            await self.state.transition(user.id, "idle", {"reason": "speech_finished"})
            await self.state.broadcast_voice(user.id, "idle")
        runtime_state.set_active_user(
            user.id,
            awaiting_command=True,
            window_seconds=FOLLOW_UP_WINDOW_SECONDS,
        )
        return self._result("success", matched_phrase, user.id, start, listening_latency)

    async def _continue_session(
        self,
        user: User,
        text: str,
        start: float,
        *,
        matched_phrase: str = "",
        wake_attempt_id: str | None = None,
        location: str | None = None,
    ) -> WakeFlowResult | None:
        """消费会话后续轮：确认/补槽优先，然后按历史上下文续接 LLM。"""

        conversation = active_conversation(self.db, user.id)
        if conversation is None:
            return None

        confirm_reply, confirmed = await confirmer.resolve(user.id, text, context=self.db)
        reply: str | None = None
        intent_name = "confirm"
        use_harness = False
        harness_done: dict[str, HarnessResult] = {}
        if confirmed:
            reply = confirm_reply
        else:
            filled_intent, follow_up_reply = slot_filler.fill(user.id, text)
            if filled_intent is not None:
                intent_name = filled_intent.name
                reply = await execute_intent(
                    self.db, filled_intent, user, command=filled_intent.raw
                )
            elif follow_up_reply is not None:
                reply = follow_up_reply
            elif self._is_followup_text(text) and self._last_assistant_asks_question(conversation):
                use_harness = True
            else:
                return None

        if runtime_state.get_pet_state(user.id) != "idle":
            await self.state.reset(user.id)
        await self.state.transition(user.id, "listening", {"source": "session_continue"})
        await self.state.transition(user.id, "thinking", {"intent": intent_name})
        harness_result: HarnessResult | None = None
        if use_harness:
            await self.state.transition(user.id, "speaking", {"intent": "unknown"})
            source = _stream_deltas(
                self.db, user.id, conversation.id, route_unknown(text), text, harness_done, location
            )
            await self.state.broadcast_voice_stream(user.id, "speaking", source)
            harness_result = harness_done.get("result")
            reply = harness_result.text if harness_result is not None else None
        elif reply is not None:
            await self.state.transition(user.id, "speaking", {"intent": intent_name})
            await self.state.broadcast_voice(user.id, "speaking", reply)

        self._append_turns(
            conversation,
            user.id,
            text,
            intent="unknown" if use_harness else intent_name,
            capability=route_unknown(text) if use_harness else None,
            source=SOURCE_FOLLOW_UP,
            matched_phrase=matched_phrase or None,
            wake_attempt_id=wake_attempt_id,
            reply=reply,
            verdict=harness_result.verdict if harness_result is not None else None,
            failed=harness_result.failed if harness_result is not None else False,
            latency_ms=harness_result.latency_ms if harness_result is not None else 0,
            llm_record_id=harness_result.record_id if harness_result is not None else None,
        )

        await self.state.transition(user.id, "idle", {"reason": "speech_finished"})
        await self.state.broadcast_voice(user.id, "idle")
        runtime_state.set_active_user(
            user.id,
            awaiting_command=True,
            window_seconds=SESSION_WINDOW.total_seconds(),
        )
        return self._result("success", matched_phrase, user.id, start)

    async def _should_continue(self, user_id: str, command: str) -> bool:
        """续接由会话/待处理状态决定，与是否命中唤醒词无关。"""

        return (
            confirmer.has_pending(user_id)
            or slot_filler.has_pending(user_id)
            or self._awaiting_command(user_id)
            or (
                self._is_followup_text(command)
                and active_conversation(self.db, user_id) is not None
            )
        )

    @staticmethod
    def _is_followup_text(text: str) -> bool:
        normalized = text.strip("，,。！!？? ")
        return any(
            normalized == word or (normalized.endswith(word) and len(normalized) <= len(word) + 2)
            for word in _FOLLOW_UP_WORDS
        )

    def _last_assistant_asks_question(self, conversation: Conversation) -> bool:
        for turn in reversed(recent_turns(self.db, conversation.id, limit=4)):
            if turn.role == ROLE_ASSISTANT:
                return turn.text.strip().endswith(("？", "?", "吗", "呢", "吧"))
        return False

    def _append_turns(
        self,
        conversation: Conversation,
        user_id: str,
        user_text: str,
        *,
        intent: str,
        capability: str | None = None,
        slots: dict[str, Any] | None = None,
        source: str,
        matched_phrase: str | None = None,
        wake_attempt_id: str | None = None,
        reply: str | None = None,
        verdict: str | None = None,
        failed: bool = False,
        latency_ms: int = 0,
        llm_record_id: str | None = None,
    ) -> None:
        safe_input = filter_text(user_text, direction="input")[1]
        append_turn(
            self.db,
            conversation,
            user_id=user_id,
            role=ROLE_USER,
            text=safe_input,
            raw_text=user_text if safe_input == user_text else None,
            intent=intent,
            capability=capability,
            slots=slots,
            source=source,
            matched_phrase=matched_phrase,
            wake_attempt_id=wake_attempt_id,
        )
        if reply is not None:
            append_turn(
                self.db,
                conversation,
                user_id=user_id,
                role=ROLE_ASSISTANT,
                text=reply,
                intent=intent,
                capability=capability,
                source=source,
                llm_record_id=llm_record_id,
                verdict=verdict,
                failed=failed,
                latency_ms=latency_ms,
            )

    # ---------- 打断二次确认（FR-035） ----------

    async def request_interrupt(self, user_id: str) -> str:
        question = self.interrupt.request(user_id)
        if self.tts is not None:
            self.tts.pause()
        await self.state.broadcast_voice(user_id, "speaking", question, prompt=True)
        return question

    async def resolve_interrupt(self, user_id: str, *, confirmed: bool) -> InterruptStatus:
        status = (
            self.interrupt.confirm(user_id) if confirmed else self.interrupt.decline(user_id)
        )
        if status is InterruptStatus.INTERRUPTED:
            if self.tts is not None:
                self.tts.interrupt()
            if runtime_state.get_pet_state(user_id) == "speaking":
                await self.state.transition(
                    user_id, "listening", {"reason": "interrupt_confirmed"}
                )
            await self.state.broadcast_voice(user_id, "speaking", "好，你说", prompt=True)
        elif status is InterruptStatus.CONTINUE and self.tts is not None:
            self.tts.resume()
        return status

    async def tick_interrupt(self, user_id: str) -> InterruptStatus:
        """超时轮询：未确认则继续播报（默认 5s）。"""

        status = self.interrupt.poll(user_id)
        if status is InterruptStatus.CONTINUE and self.tts is not None:
            self.tts.resume()
        return status

    def interrupt_status(self, user_id: str) -> InterruptStatus:
        return self.interrupt.status(user_id)

    # ---------- 内部 ----------

    def _result(
        self,
        status: str,
        matched_phrase: str,
        user_id: str | None,
        start: float,
        listening_latency_ms: float = 0.0,
    ) -> WakeFlowResult:
        return WakeFlowResult(
            status=status,
            matched_phrase=matched_phrase,
            latency_ms=(self._clock() - start) * 1000,
            listening_latency_ms=listening_latency_ms,
            user_id=user_id,
        )


# ---------------- 音频采集 / 流式识别（T049） ----------------


class AudioSource(Protocol):
    def open(self) -> None: ...

    def read(self, size: int) -> bytes: ...

    def close(self) -> None: ...


class ArecordSource:
    """PipeWire/ALSA 采集：`arecord` 原始 PCM，16kHz 单声道。"""

    def __init__(self, device: str | None = None, sample_rate: int | None = None) -> None:
        self.device = device or settings.audio_input_device
        self.sample_rate = sample_rate or settings.sample_rate
        self._process: subprocess.Popen[bytes] | None = None

    def open(self) -> None:
        self._process = subprocess.Popen(  # noqa: S603 - 固定参数，无用户输入
            [
                "arecord",
                "-q",
                "-D",
                self.device,
                "-f",
                "S16_LE",
                "-r",
                str(self.sample_rate),
                "-c",
                "1",
                "-t",
                "raw",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

    def read(self, size: int) -> bytes:
        if self._process is None or self._process.stdout is None:
            return b""
        return self._process.stdout.read(size)

    def close(self) -> None:
        if self._process is not None:
            self._process.terminate()
            self._process.wait(timeout=5)
            self._process = None


def pcm_rms(pcm: bytes) -> float:
    """16-bit 小端 PCM 的均方根能量，用于端点检测。"""

    if not pcm:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if not samples:
        return 0.0
    total = sum(int(sample) ** 2 for sample in samples)
    return float((total / len(samples)) ** 0.5)


class UtteranceEndpointer:
    """基于能量的简单端点检测：静音持续超过阈值即判定一句话结束。"""

    def __init__(
        self,
        sample_rate: int | None = None,
        chunk_bytes: int | None = None,
        energy_threshold: float = 300.0,
        silence_seconds: float = 0.8,
    ) -> None:
        rate = sample_rate or settings.sample_rate
        chunk = chunk_bytes or settings.audio_chunk_bytes
        chunk_seconds = chunk / (rate * 2)
        self.silence_chunks = max(1, round(silence_seconds / chunk_seconds))
        self.energy_threshold = energy_threshold
        self._silent = 0
        self._heard_speech = False

    def push(self, pcm: bytes) -> bool:
        if pcm_rms(pcm) >= self.energy_threshold:
            self._heard_speech = True
            self._silent = 0
            return False
        if not self._heard_speech:
            return False
        self._silent += 1
        if self._silent >= self.silence_chunks:
            self.reset()
            return True
        return False

    def reset(self) -> None:
        self._silent = 0
        self._heard_speech = False


class VoskStreamingAsr:
    """Vosk 流式识别；模型常驻内存，关键词表随用户唤醒词动态生成。"""

    def __init__(self, model_path: str | None = None, sample_rate: int | None = None) -> None:
        self.model_path = model_path or settings.vosk_model_path
        self.sample_rate = sample_rate or settings.sample_rate
        self._model: Any = None
        self._recognizer: Any = None
        self._keywords: list[str] = []

    def start(self) -> None:
        if not self.model_path or not Path(self.model_path).exists():
            raise RuntimeError("Vosk 模型路径未配置或不存在")
        vosk = importlib.import_module("vosk")
        vosk.SetLogLevel(-1)
        self._model = vosk.Model(self.model_path)
        self._build_recognizer()

    def set_keywords(self, phrases: list[str]) -> None:
        if phrases == self._keywords:
            return
        self._keywords = list(phrases)
        if self._model is not None:
            self._build_recognizer()

    def accept(self, pcm: bytes) -> str | None:
        if self._recognizer is None:
            return None
        if self._recognizer.AcceptWaveform(pcm):
            return self._result_text(self._recognizer.Result())
        return None

    def final(self) -> str:
        if self._recognizer is None:
            return ""
        return self._result_text(self._recognizer.FinalResult())

    def _build_recognizer(self) -> None:
        vosk = importlib.import_module("vosk")
        grammar = json.dumps(self._keywords, ensure_ascii=False)
        if self._keywords:
            self._recognizer = vosk.KaldiRecognizer(
                self._model, self.sample_rate, grammar
            )
        else:
            self._recognizer = vosk.KaldiRecognizer(self._model, self.sample_rate)

    @staticmethod
    def _result_text(raw: str) -> str:
        try:
            return str(json.loads(raw).get("text", "")).strip()
        except (TypeError, ValueError):
            return ""


class VoiceLoop:
    """常驻语音循环：采集 → 端点检测 → 识别 → WakeFlow。"""

    def __init__(
        self,
        *,
        source: AudioSource | None = None,
        asr: VoskStreamingAsr | None = None,
        tts: SpeechPlayer | None = None,
        session_factory: Callable[[], Session] = SessionLocal,
        state: PetStateService | None = None,
        chunk_bytes: int | None = None,
    ) -> None:
        self.source = source or ArecordSource()
        self.asr = asr or VoskStreamingAsr()
        self.tts = tts
        self.session_factory = session_factory
        self.state = state or pet_state_service
        self.chunk_bytes = chunk_bytes or settings.audio_chunk_bytes
        self._endpointer = UtteranceEndpointer(chunk_bytes=self.chunk_bytes)
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    async def run(self) -> None:
        self.source.open()
        self.asr.start()
        self._refresh_keywords()
        try:
            while not self._stopped:
                chunk = await asyncio.to_thread(self.source.read, self.chunk_bytes)
                if not chunk:
                    await asyncio.sleep(0.05)
                    continue
                self.asr.accept(chunk)
                if self._endpointer.push(chunk):
                    text = self.asr.final()
                    if text:
                        await self.handle_text(text)
        finally:
            self.source.close()

    async def handle_text(self, text: str) -> WakeFlowResult:
        with self.session_factory() as db:
            flow = WakeFlow(db, state=self.state, tts=self.tts)
            result = await flow.handle(text)
        self._refresh_keywords()
        return result

    def _refresh_keywords(self) -> None:
        with self.session_factory() as db:
            phrases = [user.wake_word for user in list_users(db)]
        self.asr.set_keywords(phrases)
