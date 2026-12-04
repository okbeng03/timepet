"""实时播报：WS 事件发布与 ui_mode 派生（FR-038）。"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.countdown import STATUS_RUNNING, Countdown
from app.services.runtime_state import runtime_state
from app.services.users import list_users
from app.ws.hub import hub

DEFAULT_TRANSITION = {"duration": 300, "easing": "ease-in-out"}


async def publish(
    event_type: str, payload: dict[str, Any], user_id: str | None = None
) -> None:
    await hub.broadcast(event_type, payload, user_id)  # type: ignore[arg-type]


async def publish_ui_mode(db: Session) -> dict[str, Any]:
    """mode = 任一用户有进行中倒计时 ? focus : normal；layout 取用户数。"""

    running = db.execute(
        select(Countdown).where(Countdown.status == STATUS_RUNNING).limit(1)
    ).scalar_one_or_none()
    mode = "focus" if running is not None else "normal"
    runtime_state.set_mode(mode)  # type: ignore[arg-type]
    runtime_state.set_layout_for_users(len(list_users(db)))

    payload: dict[str, Any] = {
        "mode": mode,
        "layout": runtime_state.layout,
        "transition": DEFAULT_TRANSITION,
    }
    await hub.broadcast("ui_mode", payload, None)
    return payload
