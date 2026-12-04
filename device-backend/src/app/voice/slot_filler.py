"""语音槽位补全：缺参意图追问与同会话窗口内填充（FR-040）。

进程内轻量实现；US3 的完整 Conversation 会话窗口（T086）落地后可替换存储。
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.runtime_state import runtime_state
from app.voice.intent import (
    Intent,
    parse_clock,
    parse_day_offset,
    parse_duration_minutes,
    parse_relative_minutes,
    strip_relative_minutes,
)

SESSION_WINDOW = timedelta(minutes=5)
_ABANDON_WORDS = ("算了", "不做了", "取消", "不用了")

_QUESTIONS = {
    "duration_minutes": "这个任务做多久呀？比如说三十分钟",
    "alarm_at": "你想设几点闹钟呀？",
    "reschedule_at": "你想改到什么时候呀？比如说明天早上七点",
    "extend_minutes": "想再加几分钟呀？",
}


@dataclass
class PendingIntent:
    intent: Intent
    missing: list[str]
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def _missing(intent: Intent) -> list[str]:
    slots = intent.slots
    name = intent.name
    if name in ("add_task", "start_pomodoro") and "duration_minutes" not in slots:
        return ["duration_minutes"]
    if name == "set_alarm" and "at" not in slots:
        return ["alarm_at"]
    if (
        name == "reschedule_task"
        and "at" not in slots
        and "start_in_minutes" not in slots
        and parse_day_offset(intent.raw) == 0
    ):
        return ["reschedule_at"]
    if name == "extend_task" and "duration_minutes" not in slots:
        return ["extend_minutes"]
    return []


class SlotFiller:
    """按用户维护待补全意图；超时或放弃即丢弃。"""

    def __init__(self, now: Any = None) -> None:
        self._pending: dict[str, PendingIntent] = {}
        self._now = now or (lambda: datetime.now(UTC))

    def has_pending(self, user_id: str) -> bool:
        return user_id in self._pending

    def _pop(self, user_id: str) -> None:
        self._pending.pop(user_id, None)
        runtime_state.set_pending_interaction(user_id, False)

    def begin(self, user_id: str, intent: Intent) -> str | None:
        """登记缺参意图并返回追问文案；无缺失则不登记。"""

        missing = _missing(intent)
        if not missing:
            self._pop(user_id)
            return None
        self._pending[user_id] = PendingIntent(
            intent=intent, missing=missing, created_at=self._now()
        )
        runtime_state.set_pending_interaction(
            user_id, True, window_seconds=SESSION_WINDOW.total_seconds()
        )
        return _QUESTIONS[missing[0]]

    def fill(self, user_id: str, text: str) -> tuple[Intent | None, str | None]:
        """用新语音填充槽位；返回 (完整意图, 追问文案)。"""

        pending = self._pending.get(user_id)
        if pending is None:
            return None, None
        if any(word in text for word in _ABANDON_WORDS):
            self._pop(user_id)
            return None, "好，那这次先不弄啦"

        if self._now() - pending.created_at > SESSION_WINDOW:
            self._pop(user_id)
            return None, "刚才那个先算啦，我们重新来吧"

        slots: dict[str, Any] = dict(pending.intent.slots)
        relative_minutes = parse_relative_minutes(text)
        if relative_minutes is not None:
            slots["start_in_minutes"] = relative_minutes
        minutes = parse_duration_minutes(strip_relative_minutes(text))
        if minutes is not None:
            slots["duration_minutes"] = minutes
        clock = parse_clock(text)
        if clock is not None:
            slots["at"] = clock.isoformat()
        day_offset = parse_day_offset(text)
        if day_offset:
            slots["day_offset"] = day_offset

        intent = replace(pending.intent, slots=slots, raw=f"{pending.intent.raw} {text}".strip())
        remaining = _missing(intent)
        if not remaining:
            self._pop(user_id)
            return intent, None

        self._pending[user_id] = PendingIntent(
            intent=intent, missing=remaining, created_at=pending.created_at
        )
        return None, _QUESTIONS[remaining[0]]


slot_filler = SlotFiller()
