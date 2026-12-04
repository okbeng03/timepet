"""进程内运行时状态快照：WS 事件与 `GET /api/state` 的单一数据源（FR-018）。"""

import time
from dataclasses import dataclass, field
from typing import Any, Literal

PetState = Literal["idle", "listening", "thinking", "speaking", "happy", "sad"]
UiMode = Literal["normal", "focus"]
UiLayout = Literal["single", "dual"]

PET_STATE_IDLE: PetState = "idle"


@dataclass
class UserRuntime:
    """单个用户的实时状态；组件只读渲染上下文。"""

    pet_state: PetState = PET_STATE_IDLE
    countdown: dict[str, Any] | None = None
    pomodoro: dict[str, Any] | None = None
    usage_limit: dict[str, Any] | None = None
    voice: dict[str, Any] = field(default_factory=lambda: {"phase": "idle"})
    ringing_alarm_id: str | None = None

    def snapshot(self, user_id: str) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "pet_state": self.pet_state,
            "countdown": self.countdown,
            "pomodoro": self.pomodoro,
            "usage_limit": self.usage_limit,
            "ringing_alarm_id": self.ringing_alarm_id,
        }


class RuntimeState:
    """内存态集合；重启后由持久化数据重建（FR-025）。"""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._users: dict[str, UserRuntime] = {}
        self.active_user_id: str | None = None
        self.active_user_at: float | None = None
        self.awaiting_command: bool = False
        self.active_window_seconds: float = 300.0
        # 有确认/补槽待处理的用户：调度器暂不打扰，避免覆盖追问文案
        # user_id -> (开始时间, 有效窗口秒数)
        self.pending_interaction_users: dict[str, tuple[float, float]] = {}
        self.mode: UiMode = "normal"
        self.layout: UiLayout = "single"

    # ---------- 用户状态 ----------

    def user(self, user_id: str) -> UserRuntime:
        return self._users.setdefault(user_id, UserRuntime())

    def get_pet_state(self, user_id: str) -> PetState:
        return self.user(user_id).pet_state

    def set_pet_state(self, user_id: str, state: PetState) -> None:
        self.user(user_id).pet_state = state

    def set_countdown(self, user_id: str, payload: dict[str, Any] | None) -> None:
        self.user(user_id).countdown = payload
        self.refresh_mode()

    def set_pomodoro(self, user_id: str, payload: dict[str, Any] | None) -> None:
        self.user(user_id).pomodoro = payload

    def set_usage_limit(self, user_id: str, payload: dict[str, Any] | None) -> None:
        self.user(user_id).usage_limit = payload

    def set_ringing_alarm(self, user_id: str, alarm_id: str | None) -> None:
        self.user(user_id).ringing_alarm_id = alarm_id

    def get_ringing_alarm(self, user_id: str) -> str | None:
        return self.user(user_id).ringing_alarm_id

    def set_voice(self, user_id: str, phase: str, text: str | None = None) -> None:
        voice: dict[str, Any] = {"phase": phase}
        if text is not None:
            voice["text"] = text
        self.user(user_id).voice = voice

    # ---------- 待交互静默期 ----------

    def set_pending_interaction(
        self,
        user_id: str,
        pending: bool,
        *,
        window_seconds: float = 300.0,
    ) -> None:
        if pending:
            self.pending_interaction_users[user_id] = (
                time.monotonic(),
                window_seconds,
            )
        else:
            self.pending_interaction_users.pop(user_id, None)

    def has_pending_interaction(self, user_id: str) -> bool:
        entry = self.pending_interaction_users.get(user_id)
        if entry is None:
            return False
        started_at, window_seconds = entry
        if time.monotonic() - started_at > window_seconds:
            self.pending_interaction_users.pop(user_id, None)
            return False
        return True

    # ---------- 界面模式 ----------

    def set_mode(self, mode: UiMode) -> UiMode:
        self.mode = mode
        return self.mode

    def refresh_mode(self) -> UiMode:
        """mode = 任一用户有进行中倒计时 ? focus : normal（FR-038）。"""

        running = any(
            isinstance(state.countdown, dict) and state.countdown.get("status") == "running"
            for state in self._users.values()
        )
        self.mode = "focus" if running else "normal"
        return self.mode

    def set_active_user(
        self,
        user_id: str | None,
        *,
        awaiting_command: bool = False,
        window_seconds: float = 300.0,
    ) -> None:
        self.active_user_id = user_id
        self.active_user_at = time.monotonic() if user_id is not None else None
        self.awaiting_command = awaiting_command and user_id is not None
        self.active_window_seconds = window_seconds

    def clear_awaiting_command(self) -> None:
        """命令已受理：关闭无唤醒词续接窗口，但不重置用户激活时间。"""

        self.awaiting_command = False

    def set_layout_for_users(self, user_count: int) -> UiLayout:
        self.layout = "single" if user_count <= 1 else "dual"
        return self.layout

    # ---------- 快照 ----------

    def users_snapshot(self, user_ids: list[str]) -> list[dict[str, Any]]:
        return [self.user(user_id).snapshot(user_id) for user_id in user_ids]

    def ui_snapshot(self) -> dict[str, str]:
        return {"mode": self.mode, "layout": self.layout}


runtime_state = RuntimeState()
