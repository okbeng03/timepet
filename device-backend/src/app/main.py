"""设备端 FastAPI 应用入口。"""

import argparse
import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from app.api.router import api_router
from app.core.config import settings
from app.core.errors import AppError, app_error_handler, unexpected_error_handler
from app.core.logging import setup_logging
from app.models.db import init_db
from app.services.pet_state import pet_state_service
from app.tts.piper_engine import SpeechPlayer, build_default_player
from app.ws.debug_mic import debug_mic_endpoint
from app.ws.hub import hub

logger = logging.getLogger(__name__)


def _enable_debug_mode() -> None:
    """调试模式：放开浏览器麦克风调试通道并打开详细日志。"""

    settings.debug_browser_mic = True
    settings.log_level = "DEBUG"


if settings.debug:
    _enable_debug_mode()


async def _run_event_outbox_loop() -> None:
    """把 admin 写入的事件发布到设备 WS，供画布实时刷新。"""

    from sqlalchemy import select

    from app.models.db import SessionLocal
    from app.services.realtime import publish
    from timepet_core.events import OutboxEvent, mark_published

    while True:
        await asyncio.sleep(0.5)
        try:
            with SessionLocal() as db:
                pending = list(
                    db.execute(
                        select(OutboxEvent)
                        .where(OutboxEvent.published.is_(False))
                        .order_by(OutboxEvent.created_at)
                        .limit(50)
                    ).scalars()
                )
                for event in pending:
                    payload = dict(event.payload)
                    if event.event_type == "status_summary" and event.user_id:
                        from app.services.status import status_summary
                        from app.services.tasks import current_countdown_payload

                        payload = {
                            "user_id": event.user_id,
                            **status_summary(db, event.user_id),
                            "countdown": current_countdown_payload(db, event.user_id),
                        }
                    await publish(event.event_type, payload, event.user_id)
                    mark_published(db, event)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 事件推送失败不能影响设备本地功能
            logger.exception("event outbox loop failed")


async def _run_scheduler_loop() -> None:
    """每秒推进闹钟、任务提醒、倒计时与番茄钟；异常不中断本地功能。"""

    from app.models.db import SessionLocal
    from app.services.scheduler import Scheduler

    scheduler = Scheduler()
    try:
        with SessionLocal() as db:
            scheduler.restore(db)
    except Exception:  # noqa: BLE001 - 恢复失败仍继续尝试实时调度
        logger.exception("scheduler restore failed")
    while True:
        await asyncio.sleep(1)
        try:
            with SessionLocal() as db:
                await scheduler.tick(db)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 调度失败不能拖垮设备
            logger.exception("scheduler tick failed")


async def _run_voice_loop(player: SpeechPlayer | None = None) -> None:
    """语音管线常驻任务：失败只降级语音能力，不影响时间管理（FR-024）。"""

    from app.voice.pipeline import VoiceLoop

    loop = VoiceLoop(tts=player or build_default_player())
    try:
        await loop.run()
    except asyncio.CancelledError:
        loop.stop()
        raise
    except Exception:  # noqa: BLE001 - 采集/模型异常不应拖垮主服务
        logger.exception("voice loop stopped, fallback to local-only mode")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    setup_logging(settings.log_level)
    if settings.debug:
        logger.warning("debug mode enabled: browser mic debug on, log level DEBUG")
    init_db()
    from app.core.seed import seed_device
    from app.models.db import SessionLocal

    with SessionLocal() as seed_session:
        seed_device(seed_session)

    # 所有 speaking 文案统一由状态服务广播并发声（包括调度器与任务端点）。
    speech_player = build_default_player()
    prompt_player = build_default_player(prompt=True)
    pet_state_service.set_tts(speech_player, prompt_tts=prompt_player)

    voice_task: asyncio.Task[None] | None = None
    if settings.voice_enabled:
        voice_task = asyncio.create_task(_run_voice_loop(speech_player), name="voice-loop")
    scheduler_task = asyncio.create_task(_run_scheduler_loop(), name="scheduler-loop")
    event_task = asyncio.create_task(_run_event_outbox_loop(), name="event-outbox-loop")

    yield

    scheduler_task.cancel()
    with suppress(asyncio.CancelledError):
        await scheduler_task
    event_task.cancel()
    with suppress(asyncio.CancelledError):
        await event_task
    if voice_task is not None:
        voice_task.cancel()
        with suppress(asyncio.CancelledError):
            await voice_task


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(Exception, unexpected_error_handler)
app.include_router(api_router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.websocket("/ws/debug/mic")
async def websocket_debug_mic(websocket: WebSocket) -> None:
    """开发调试：浏览器麦克风 PCM 流（`TIMEPET_DEBUG_BROWSER_MIC=true` 时启用）。"""

    await debug_mic_endpoint(websocket)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """单向推送通道：前端不发送业务消息，仅保持连接。"""

    await hub.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(websocket)
    except Exception:  # noqa: BLE001 - 任何异常都按断开处理
        hub.disconnect(websocket)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TimePet device backend")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--debug", action="store_true", help="开启业务调试接口并启用 reload")
    parser.add_argument(
        "--debugger",
        action="store_true",
        help="启动 debugpy 监听 5678，供 IDE 附加后单步调试（自动关闭 reload）",
    )
    parser.add_argument("--debugger-port", type=int, default=5678)
    parser.add_argument(
        "--wait-for-debugger",
        action="store_true",
        help="等待 IDE 附加后才启动服务",
    )
    args = parser.parse_args()

    if args.debug:
        os.environ["TIMEPET_DEBUG"] = "1"
        settings.debug = True
        _enable_debug_mode()

    # debugpy 无法跟随 uvicorn reload 的子进程，因此调试源码时强制关闭 reload。
    reload = args.debug and not args.debugger

    if args.debugger:
        import debugpy

        debugpy.listen(("127.0.0.1", args.debugger_port))
        print(
            f"debugpy listening on 127.0.0.1:{args.debugger_port}; "
            "attach IDE and set breakpoints in app/voice/pipeline.py",
            flush=True,
        )
        if args.wait_for_debugger:
            debugpy.wait_for_client()
            print("debugger attached", flush=True)

    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=reload)
