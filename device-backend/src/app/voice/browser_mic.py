"""开发调试：浏览器麦克风音频经 WS 灌入同一 ASR/唤醒管线（默认关闭）。

仅用于本机开发验证；树莓派正式运行仍走 `arecord` 采集（FR-024）。
"""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any, Protocol

from fastapi import WebSocket

from app.models.db import SessionLocal
from app.services.users import list_users
from app.voice.pipeline import UtteranceEndpointer, VoskStreamingAsr, WakeFlow

logger = logging.getLogger(__name__)


class StreamingAsr(Protocol):
    def start(self) -> None: ...

    def set_keywords(self, phrases: list[str]) -> None: ...

    def accept(self, pcm: bytes) -> str | None: ...

    def final(self) -> str: ...


class Endpointer(Protocol):
    def push(self, pcm: bytes) -> bool: ...


class BrowserMicSession:
    """按连接维护一份流式识别状态；一句话结束即触发 WakeFlow。"""

    def __init__(
        self,
        websocket: WebSocket,
        *,
        asr: StreamingAsr | None = None,
        endpointer: Endpointer | None = None,
        session_factory: Callable[[], AbstractContextManager[Any]] = SessionLocal,
        flow_factory: Callable[[Any], Any] | None = None,
        keywords_provider: Callable[[], list[str]] | None = None,
    ) -> None:
        self.websocket = websocket
        self.asr: StreamingAsr = asr or VoskStreamingAsr()
        self.endpointer: Endpointer = endpointer or UtteranceEndpointer()
        self._session_factory = session_factory
        self._flow_factory = flow_factory or (lambda db: WakeFlow(db))
        self._keywords_provider = keywords_provider
        self._ready = False

    async def start(self) -> bool:
        try:
            self.asr.start()
        except Exception:  # noqa: BLE001 - 模型/依赖缺失属可恢复调试错误
            logger.exception("browser mic asr unavailable")
            await self._send(
                {
                    "type": "error",
                    "message": "语音识别模型未就绪，请配置 Vosk 模型后重试",
                }
            )
            await self.websocket.close(code=1011)
            return False

        self._refresh_keywords()
        self._ready = True
        await self._send({"type": "ready"})
        return True

    async def feed(self, pcm: bytes) -> None:
        if not self._ready or not pcm:
            return
        self.asr.accept(pcm)
        if self.endpointer.push(pcm):
            text = self.asr.final()
            await self._handle(text)

    async def _handle(self, text: str) -> None:
        await self._send({"type": "asr_final", "text": text})
        if not text.strip():
            return

        with self._session_factory() as db:
            flow = self._flow_factory(db)
            result = await flow.handle(text)

        await self._send(
            {
                "type": "wake_result",
                "status": result.status,
                "user_id": result.user_id,
                "matched_phrase": result.matched_phrase,
            }
        )
        self._refresh_keywords()

    def _refresh_keywords(self) -> None:
        if self._keywords_provider is not None:
            self.asr.set_keywords(self._keywords_provider())
            return
        with self._session_factory() as db:
            self.asr.set_keywords([user.wake_word for user in list_users(db)])

    async def _send(self, payload: dict[str, Any]) -> None:
        try:
            await self.websocket.send_json(payload)
        except Exception:  # noqa: BLE001 - 对端已断开时忽略
            logger.debug("browser mic send failed", exc_info=True)
