"""`GET /api/state`：重连对齐用运行时快照与校时基准（FR-005/FR-018）。"""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.db import get_db
from app.services import pomodoro as pomodoro_service
from app.services import tasks as task_service
from app.services.runtime_state import runtime_state
from app.services.users import list_users

router = APIRouter()


@router.get("/state")
def read_state(db: Session = Depends(get_db)) -> dict[str, Any]:
    users = list_users(db)

    # layout 由已配置用户档案数量判定（FR-038）
    runtime_state.set_layout_for_users(len(users))

    entries: list[dict[str, Any]] = []
    any_running = False
    for user in users:
        entry = runtime_state.user(user.id).snapshot(user.id)
        entry["wake_word"] = user.wake_word
        entry["avatar_ref"] = user.avatar_ref
        countdown = task_service.current_countdown_payload(db, user.id)
        entry["countdown"] = countdown
        any_running = any_running or bool(countdown and countdown.get("status") == "running")

        session = pomodoro_service.active_session(db, user.id)
        entry["pomodoro"] = _pomodoro_snapshot(db, session)
        entries.append(entry)

    runtime_state.set_mode("focus" if any_running else "normal")
    runtime_state.active_user_id = runtime_state.active_user_id  # 保留当前活动用户

    return ok(
        {
            "active_user_id": runtime_state.active_user_id,
            "users": entries,
            "server_time": datetime.now(UTC).isoformat(),
            "ui": runtime_state.ui_snapshot(),
        }
    )


def _pomodoro_snapshot(db: Session, session: Any) -> dict[str, Any] | None:
    if session is None:
        return None
    from app.services import countdown as countdown_service

    countdown = countdown_service.running_for_pomodoro(db, session.id)
    if countdown is not None:
        return pomodoro_service.pomodoro_payload(session, countdown)
    phase = "break" if session.status == "breaking" else "focus"
    return {
        "phase": phase,
        "remaining_seconds": 0,
        "round": session.rounds_completed + 1,
    }
