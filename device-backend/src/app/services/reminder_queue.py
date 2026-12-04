"""提醒队列与播报编排 + 过期任务提醒（T071，FR-029）。"""

from collections import deque
from datetime import datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import utc_naive_to_local
from app.models.task import (
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_TIME_ENDED,
    Task,
)

DEFAULT_WINDOWS = [
    {"start": "12:00", "end": "13:00"},
    {"start": "19:00", "end": "20:00"},
]


def _parse_clock(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def in_reminder_window(
    now: datetime, windows: list[dict[str, str]] | None = None
) -> bool:
    """按家长的提醒时段判断当前是否处在提醒窗口内。"""

    for window in windows or DEFAULT_WINDOWS:
        start = _parse_clock(window["start"])
        end = _parse_clock(window["end"])
        if start <= utc_naive_to_local(now).time() < end:
            return True
    return False


def expired_tasks(db: Session, user_id: str, *, now: datetime) -> list[Task]:
    """过期未完成：开始时间已过且仍未完成的任务（FR-029）。"""

    stmt = (
        select(Task)
        .where(
            Task.user_id == user_id,
            Task.start_at < now,
            Task.status.in_(
                [
                    STATUS_PENDING,
                    STATUS_REMINDER_UNCONFIRMED,
                    STATUS_IN_PROGRESS,
                    STATUS_TIME_ENDED,
                ]
            ),
        )
        .order_by(Task.start_at)
    )
    return list(db.execute(stmt).scalars())


class ReminderQueue:
    """串行播报：同一时刻只播一条，避免多任务提醒互相打断。"""

    def __init__(self) -> None:
        self._messages: deque[tuple[str | None, str]] = deque()

    def enqueue_event(
        self, event_type: str, payload: dict[str, Any], user_id: str | None = None
    ) -> str | None:
        message: str | None = None
        if event_type == "task_reminder":
            name = payload.get("name", "任务")
            start_at = payload.get("start_at")
            if payload.get("kind") == "pre_start":
                message = f"计划 {_clock_text(start_at)} 开始的{name}任务即将开始"
            else:
                message = f"{name}任务该开始啦，说一声「开始」就来啦"
        elif event_type == "alarm_fired":
            message = f"闹钟响啦，{payload.get('trigger_time', '')}".strip()
        if message:
            self._messages.append((user_id, message))
        return message

    def next_item(self) -> tuple[str | None, str] | None:
        return self._messages.popleft() if self._messages else None

    def next_message(self) -> str | None:
        item = self.next_item()
        return item[1] if item else None

    def __len__(self) -> int:
        return len(self._messages)


def _clock_text(start_at: Any) -> str:
    if isinstance(start_at, str):
        try:
            moment = datetime.fromisoformat(start_at)
        except ValueError:
            return ""
        return utc_naive_to_local(moment).strftime("%H:%M")
    return ""
