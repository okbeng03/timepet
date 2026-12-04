"""播报期打断二次确认（FR-035）：确认才终止，超时/拒绝继续播报。"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from app.core.config import settings

DEFAULT_TIMEOUT_SECONDS = 5.0
INTERRUPT_QUESTION = "还没讲完，要打断吗？"


class InterruptStatus(StrEnum):
    """打断流程状态。"""

    IDLE = "idle"
    PENDING = "pending"
    CONTINUE = "continue"
    INTERRUPTED = "interrupted"


@dataclass
class _Pending:
    deadline: float


class InterruptCoordinator:
    """按用户维护待确认的打断请求；超时即视为继续播报。"""

    def __init__(
        self,
        timeout_seconds: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        timeout = timeout_seconds
        if timeout is None:
            timeout = getattr(settings, "interrupt_timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
        self.timeout_seconds = timeout
        self._clock = clock
        self._pending: dict[str, _Pending] = {}

    def request(self, user_id: str) -> str:
        """发起打断请求，返回需播报的询问文案。"""

        self._pending[user_id] = _Pending(deadline=self._clock() + self.timeout_seconds)
        return INTERRUPT_QUESTION

    def status(self, user_id: str) -> InterruptStatus:
        pending = self._pending.get(user_id)
        if pending is None:
            return InterruptStatus.IDLE
        if self._clock() >= pending.deadline:
            return InterruptStatus.IDLE
        return InterruptStatus.PENDING

    def poll(self, user_id: str) -> InterruptStatus:
        """检查超时：到点自动继续播报并清除请求。"""

        pending = self._pending.get(user_id)
        if pending is None:
            return InterruptStatus.IDLE
        if self._clock() >= pending.deadline:
            del self._pending[user_id]
            return InterruptStatus.CONTINUE
        return InterruptStatus.PENDING

    def confirm(self, user_id: str) -> InterruptStatus:
        """用户明确确认打断。"""

        if self._pending.pop(user_id, None) is None:
            return InterruptStatus.IDLE
        return InterruptStatus.INTERRUPTED

    def decline(self, user_id: str) -> InterruptStatus:
        """用户表示不打断 / 否定回答。"""

        if self._pending.pop(user_id, None) is None:
            return InterruptStatus.IDLE
        return InterruptStatus.CONTINUE

    def clear(self, user_id: str) -> None:
        self._pending.pop(user_id, None)
