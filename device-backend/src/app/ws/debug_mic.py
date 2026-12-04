"""`/ws/debug/mic`：浏览器麦克风调试入口（默认关闭，仅开发验证）。"""

import json
import logging
from contextlib import suppress

from fastapi import WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.voice.browser_mic import BrowserMicSession

logger = logging.getLogger(__name__)

DISABLED_CODE = 4404


async def debug_mic_endpoint(websocket: WebSocket) -> None:
    """二进制帧 = Int16 单声道 16k PCM；文本帧仅支持 `{"type":"stop"}`。"""

    if not settings.debug_browser_mic:
        await websocket.close(code=DISABLED_CODE)
        return

    await websocket.accept()
    session = BrowserMicSession(websocket)
    if not await session.start():
        return

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            pcm = message.get("bytes")
            if pcm:
                await session.feed(pcm)
                continue

            raw = message.get("text")
            if raw and _is_stop(raw):
                break
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - 调试通道异常不拖垮主服务
        logger.exception("debug mic session failed")
    finally:
        with suppress(Exception):
            await websocket.close()


def _is_stop(raw: str) -> bool:
    try:
        return bool(json.loads(raw).get("type") == "stop")
    except (TypeError, ValueError):
        return False
