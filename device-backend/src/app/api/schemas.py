"""设备端 REST 请求体与序列化（与 contracts/device-api.md 对齐）。"""

from datetime import datetime, time
from typing import Any

from pydantic import BaseModel

from app.models.alarm import Alarm
from app.models.base import iso_utc
from app.models.countdown import Countdown
from app.models.task import Task


class TaskCreateRequest(BaseModel):
    user_id: str
    name: str
    duration_minutes: int
    start_at: datetime | None = None


class CancelRequest(BaseModel):
    remark: str | None = None


class RescheduleRequest(BaseModel):
    new_start_at: datetime
    remark: str | None = None


class ExtendRequest(BaseModel):
    added_minutes: int
    remark: str | None = None


class AlarmCreateRequest(BaseModel):
    user_id: str
    trigger_time: time
    repeat_rule: str


class SnoozeRequest(BaseModel):
    minutes: int = 5


class PomodoroStartRequest(BaseModel):
    user_id: str
    task_id: str | None = None
    focus_minutes: int = 25
    break_minutes: int = 5


def task_payload(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "parent_task_id": task.parent_task_id,
        "user_id": task.user_id,
        "name": task.name,
        "duration_minutes": task.duration_minutes,
        "start_at": iso_utc(task.start_at),
        "points_value": task.points_value,
        "status": task.status,
        "remark": task.remark,
    }


def alarm_payload(alarm: Alarm) -> dict[str, Any]:
    return {
        "id": alarm.id,
        "user_id": alarm.user_id,
        "trigger_time": alarm.trigger_time.strftime("%H:%M"),
        "repeat_rule": alarm.repeat_rule,
        "enabled": alarm.enabled,
        "next_trigger_at": (
            iso_utc(alarm.next_trigger_at) if alarm.next_trigger_at else None
        ),
    }


def countdown_payload(countdown: Countdown) -> dict[str, Any]:
    return {
        "countdown_id": countdown.id,
        "task_id": countdown.task_id,
        "pomodoro_session_id": countdown.pomodoro_session_id,
        "phase": countdown.phase,
        "total_seconds": countdown.total_seconds,
        "remaining_seconds": countdown.total_seconds,
        "status": countdown.status,
        "ends_at": iso_utc(countdown.ends_at),
    }
