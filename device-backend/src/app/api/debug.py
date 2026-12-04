"""调试能力：开关查询、浏览器识别文本注入（默认关闭）。"""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.response import ok
from app.models.db import get_db
from app.voice.pipeline import WakeFlow

router = APIRouter()


class DebugAsrRequest(BaseModel):
    text: str
    location: str | None = None


@router.get("/debug/config")
def read_debug_config() -> dict[str, Any]:
    return ok(
        {
            "browser_mic": settings.debug_browser_mic,
            "voice_enabled": settings.voice_enabled,
            "vosk_model_ready": bool(
                settings.vosk_model_path and Path(settings.vosk_model_path).exists()
            ),
        }
    )


@router.post("/debug/asr")
async def debug_asr(
    payload: DebugAsrRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    """浏览器 Web Speech 识别出的文本，走与设备麦克风相同的 WakeFlow。"""

    if not settings.debug_browser_mic:
        raise AppError(code=4030, msg="调试能力没有开启", status_code=403)

    result = await WakeFlow(db).handle(payload.text, location=payload.location)
    return ok(
        {
            "status": result.status,
            "user_id": result.user_id,
            "matched_phrase": result.matched_phrase,
        }
    )
