"""WS 事件信封：所有含用户维度的事件 MUST 携带 user_id（FR-018）。"""

from typing import Any, Literal

EventType = Literal[
    "pet_state",
    "voice_text",
    "voice_speak",
    "voice_control",
    "countdown",
    "task_reminder",
    "alarm_fired",
    "alarm_cleared",
    "pomodoro",
    "pomodoro_stopped",
    "points",
    "status_summary",
    "chat_limit",
    "ui_mode",
    "theme_changed",
    "schema_changed",
]


def envelope(
    event_type: EventType,
    payload: dict[str, Any],
    user_id: str | None = None,
) -> dict[str, Any]:
    """构造事件：`{type, payload}`，payload 内注入 user_id。"""

    data = dict(payload)
    if user_id is not None:
        data["user_id"] = user_id
    return {"type": event_type, "payload": data}
