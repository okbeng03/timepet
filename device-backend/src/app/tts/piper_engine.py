"""TTS 出口：piper 本机播报 / 浏览器 Web Speech 播报 / 无声回退（FR-035）。

piper 不可用时按 `TIMEPET_TTS_MODE` 降级为浏览器事件播报或无声，
不影响时间管理功能（FR-024）。
"""

import asyncio
import logging
import re
import shutil
import signal
from collections.abc import AsyncIterator
from contextlib import suppress
from contextvars import ContextVar
from pathlib import Path
from typing import Protocol

from app.core.config import settings
from app.services.runtime_state import runtime_state
from app.ws.hub import hub

logger = logging.getLogger(__name__)

_EMOJI_RE = re.compile(
    "["
    "\U0001f000-\U0001faff"
    "\U00002600-\U000027bf"
    "\U00002b00-\U00002bff"
    "\U00002300-\U000023ff"
    "\U00003297\U00003299"
    "\ufe0f\u200d\u20e3"
    "]+"
)


def strip_emojis(text: str) -> str:
    """去掉会被 TTS 误读的 emoji；仅用于语音播报，不改写展示文本。"""

    return _EMOJI_RE.sub("", text)


# 播报文案的用户归属由状态服务在调用 speak 的上下文中注入。
voice_user_id: ContextVar[str | None] = ContextVar("voice_user_id", default=None)


def _current_user_id() -> str | None:
    return voice_user_id.get() or runtime_state.active_user_id


async def _single(text: str) -> AsyncIterator[str]:
    if text:
        yield text


class SpeechPlayer(Protocol):
    """播报能力契约：打断确认流程依赖 pause/resume/interrupt。"""

    async def speak(self, text: str, *, phase: str = "speaking") -> None: ...

    async def speak_stream(
        self, chunks: AsyncIterator[str], *, phase: str = "speaking"
    ) -> None: ...

    def pause(self) -> None: ...

    def resume(self) -> None: ...

    def interrupt(self) -> None: ...


class NullPlayer:
    """无音频环境（测试/未装 piper）：只记录文本。"""

    def __init__(self) -> None:
        self.spoken: list[str] = []

    async def speak(self, text: str, *, phase: str = "speaking") -> None:
        clean = strip_emojis(text)
        if not clean.strip():
            return
        self.spoken.append(clean)
        logger.debug("tts skipped (no engine, phase=%s): %s", phase, clean)

    async def speak_stream(self, chunks: AsyncIterator[str], *, phase: str = "speaking") -> None:
        parts = [part async for part in chunks if part.strip()]
        if parts:
            await self.speak("".join(parts), phase=phase)

    def pause(self) -> None:
        return None

    def resume(self) -> None:
        return None

    def interrupt(self) -> None:
        return None


class RemotePlayer:
    """把播报交给前端浏览器（Web Speech API），通过 WS 事件传递语义。"""

    def __init__(self, *, prompt: bool = False) -> None:
        self.prompt = prompt
        self._tasks: set[asyncio.Task[None]] = set()

    async def _send(self, text: str, *, phase: str, stream: bool, seq: int, final: bool) -> None:
        payload: dict[str, object] = {
            "text": text,
            "prompt": self.prompt,
            "phase": phase,
        }
        if stream:
            payload.update({"stream": True, "seq": seq, "final": final})
        await hub.broadcast("voice_speak", payload, _current_user_id())

    async def speak(self, text: str, *, phase: str = "speaking") -> None:
        clean = strip_emojis(text)
        if not clean.strip():
            return
        await self._send(clean, phase=phase, stream=False, seq=0, final=True)

    async def speak_stream(self, chunks: AsyncIterator[str], *, phase: str = "speaking") -> None:
        seq = 0
        pending: str | None = None
        async for chunk in chunks:
            clean = strip_emojis(chunk)
            if not clean.strip():
                continue
            if pending is not None:
                await self._send(pending, phase=phase, stream=True, seq=seq, final=False)
                seq += 1
            pending = clean
        if pending is not None:
            await self._send(pending, phase=phase, stream=True, seq=seq, final=True)

    def pause(self) -> None:
        self._control("pause")

    def resume(self) -> None:
        self._control("resume")

    def interrupt(self) -> None:
        self._control("interrupt")

    def _control(self, action: str) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning("browser tts control %s ignored: no running loop", action)
            return
        task = loop.create_task(
            hub.broadcast("voice_control", {"action": action}, _current_user_id())
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


class PiperPlayer:
    """调用 piper CLI 合成，经 aplay 播放；支持挂起/继续/终止。"""

    def __init__(
        self,
        model_path: str | None = None,
        binary: str | None = None,
        sink_command: str | None = None,
    ) -> None:
        self.binary = binary or settings.piper_binary
        self.model_path = model_path or settings.piper_model_path
        self.sink_command = sink_command or settings.audio_sink_command
        self._tts_process: asyncio.subprocess.Process | None = None
        self._sink_process: asyncio.subprocess.Process | None = None

    @property
    def available(self) -> bool:
        return bool(
            shutil.which(self.binary)
            and self.model_path
            and Path(self.model_path).exists()
        )

    async def speak(self, text: str, *, phase: str = "speaking") -> None:
        await self.speak_stream(_single(text), phase=phase)

    async def speak_stream(self, chunks: AsyncIterator[str], *, phase: str = "speaking") -> None:
        if not self.available:
            logger.warning("piper unavailable, skip speech")
            return

        tts = await asyncio.create_subprocess_exec(
            self.binary,
            "--model",
            self.model_path,
            "--output-raw",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        assert tts.stdin is not None
        assert tts.stdout is not None
        self._tts_process = tts
        self._sink_process = await asyncio.create_subprocess_shell(
            self.sink_command,
            stdin=tts.stdout,  # type: ignore[arg-type]
        )
        try:
            async for chunk in chunks:
                clean = strip_emojis(chunk)
                if not clean.strip():
                    continue
                tts.stdin.write(clean.encode("utf-8"))
                await tts.stdin.drain()
            tts.stdin.close()
            await self._sink_process.wait()
        finally:
            await self._cleanup()

    def pause(self) -> None:
        self._signal(signal.SIGSTOP)

    def resume(self) -> None:
        self._signal(signal.SIGCONT)

    def interrupt(self) -> None:
        for process in (self._tts_process, self._sink_process):
            if process is not None and process.returncode is None:
                process.terminate()

    # ---------- 内部 ----------

    def _signal(self, sig: signal.Signals) -> None:
        process = self._sink_process
        if process is not None and process.returncode is None:
            with suppress(ProcessLookupError):
                process.send_signal(sig) 

    async def _cleanup(self) -> None:
        for process in (self._tts_process, self._sink_process):
            if process is not None and process.returncode is None:
                process.terminate()
                await process.wait()
        self._tts_process = None
        self._sink_process = None


def build_default_player(*, prompt: bool = False) -> SpeechPlayer:
    """按 `tts_mode` 选择播报出口。

    auto：piper 可用则本机播报，否则交给浏览器；
    backend：只用 piper（不可用时退回无声，保持旧行为）；
    browser：只用浏览器；off：无声。
    """

    mode = settings.tts_mode.strip().lower()
    player = PiperPlayer()
    if mode == "backend" or (mode == "auto" and player.available):
        if player.available:
            return player
        logger.warning("piper 未就绪，使用无声播放器（本地时间管理不受影响）")
        return NullPlayer()
    if mode in {"auto", "browser"}:
        logger.info("tts via browser speech synthesis (prompt=%s)", prompt)
        return RemotePlayer(prompt=prompt)
    logger.warning("unknown tts_mode=%s, 使用无声播放器", mode)
    return NullPlayer()
