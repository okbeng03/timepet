"""番茄钟端点（FR-009）。"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.schemas import PomodoroStartRequest, countdown_payload
from app.core.response import ok
from app.models.base import iso_utc
from app.models.db import get_db
from app.services import countdown as countdown_service
from app.services import pomodoro as pomodoro_service
from app.services.realtime import publish, publish_ui_mode
from app.services.runtime_state import runtime_state

router = APIRouter()


@router.post("/pomodoro/start")
async def start_pomodoro(
    payload: PomodoroStartRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    session, countdown = pomodoro_service.start_pomodoro(
        db,
        user_id=payload.user_id,
        task_id=payload.task_id,
        focus_minutes=payload.focus_minutes,
        break_minutes=payload.break_minutes,
    )
    await publish("countdown", countdown_payload(countdown), payload.user_id)
    pomodoro_payload = pomodoro_service.pomodoro_payload(session, countdown)
    await publish("pomodoro", pomodoro_payload, payload.user_id)
    runtime_state.set_pomodoro(payload.user_id, pomodoro_payload)
    await publish_ui_mode(db)
    return ok(
        {
            "session_id": session.id,
            "phase": countdown.phase,
            "ends_at": iso_utc(countdown.ends_at),
        }
    )


@router.post("/pomodoro/{session_id}/stop")
async def stop_pomodoro(session_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    session = pomodoro_service.get_session(db, session_id)
    running = countdown_service.running_for_pomodoro(db, session_id)
    rounds = pomodoro_service.stop_pomodoro(db, session_id=session_id)
    if running is not None:
        countdown_data = countdown_payload(running)
        await publish("countdown", countdown_data, session.user_id)
        runtime_state.set_countdown(session.user_id, countdown_data)
    await publish(
        "pomodoro_stopped",
        {"pomodoro_session_id": session_id, "rounds_completed": rounds},
        session.user_id,
    )
    runtime_state.set_pomodoro(session.user_id, None)
    return ok({"rounds_completed": rounds})
