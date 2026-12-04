"""语音动作的人在回路交互（FR-006/FR-033）。

与槽位补全分离：补全用于收集参数，确认负责授权不可逆动作，追问负责采集动作原因。
"""

import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.runtime_state import runtime_state

CONFIRM_WINDOW = timedelta(minutes=1)
_APPROVE_WORDS = ("确认", "是的", "对", "好的", "嗯", "确定", "可以", "开始")
_REJECT_WORDS = ("取消", "不用", "不要", "算了", "不弄了")
_SKIP_WORDS = ("算了", "不用了", "不知道", "不想说")

Action = Callable[..., Awaitable[str]]
QuestionAnswer = Callable[[Any, str], Awaitable[str]]


@dataclass(frozen=True)
class ConfirmationPrompt:
    """一次确认动作的播报文案。"""

    question: str
    cancel_reply: str
    reject_words: tuple[str, ...] = ()
    cancel_action: Action | None = None


def action_prompt(action: str, subject: str) -> ConfirmationPrompt:
    """按动作和对象生成确认文案，不绑定具体业务动作。"""

    reject_words: tuple[str, ...] = (f"不{action}", f"别{action}")
    if action:
        reject_words += (f"不{action[0]}了",)
    return ConfirmationPrompt(
        question=f"确认{action}{subject}吗？",
        cancel_reply=f"好，那先不{action}啦",
        reject_words=reject_words,
    )


@dataclass
class PendingConfirmation:
    action: Action
    prompt: ConfirmationPrompt
    takes_context: bool = False
    cancel_takes_context: bool = False
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class PendingQuestion:
    question: str
    answer: QuestionAnswer
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


Pending = PendingConfirmation | PendingQuestion


class Confirmer:
    def __init__(self, now: Any = None) -> None:
        self._pending: dict[str, Pending] = {}
        self._now = now or (lambda: datetime.now(UTC))

    def has_pending(self, user_id: str) -> bool:
        return user_id in self._pending

    def _pop(self, user_id: str) -> None:
        self._pending.pop(user_id, None)
        runtime_state.set_pending_interaction(user_id, False)

    def begin(self, user_id: str, prompt: ConfirmationPrompt, action: Action) -> str:
        takes_context = bool(inspect.signature(action).parameters)
        cancel_takes_context = bool(
            prompt.cancel_action is not None
            and inspect.signature(prompt.cancel_action).parameters
        )
        self._pending[user_id] = PendingConfirmation(
            action=action,
            prompt=prompt,
            takes_context=takes_context,
            cancel_takes_context=cancel_takes_context,
            created_at=self._now(),
        )
        runtime_state.set_pending_interaction(
            user_id, True, window_seconds=CONFIRM_WINDOW.total_seconds()
        )
        return prompt.question

    def ask(self, user_id: str, question: str, answer: QuestionAnswer) -> str:
        """登记需要自由文本回答的追问，并返回追问文案。"""

        self._pending[user_id] = PendingQuestion(
            question=question, answer=answer, created_at=self._now()
        )
        runtime_state.set_pending_interaction(
            user_id, True, window_seconds=CONFIRM_WINDOW.total_seconds()
        )
        return question

    @staticmethod
    async def _run_action(action: Action, context: Any, takes_context: bool) -> str:
        if takes_context:
            return await action(context)
        return await action()

    async def resolve(
        self, user_id: str, text: str, *, context: Any = None
    ) -> tuple[str | None, bool]:
        """消费确认/追问答复；返回 (播报文案, 是否已处理)。"""

        pending = self._pending.get(user_id)
        if pending is None:
            return None, False
        if isinstance(pending, PendingQuestion):
            return await self._resolve_question(user_id, pending, text, context)

        reject_words = (*_REJECT_WORDS, *pending.prompt.reject_words)
        if any(word in text for word in reject_words):
            self._pop(user_id)
            cancel_action = pending.prompt.cancel_action
            if cancel_action is None:
                return pending.prompt.cancel_reply, True
            reply = await self._run_action(
                cancel_action, context, pending.cancel_takes_context
            )
            return reply, True
        if not any(word in text for word in _APPROVE_WORDS):
            return None, False
        if self._now() - pending.created_at > CONFIRM_WINDOW:
            self._pop(user_id)
            return "刚才那个确认超时啦，我们重新来吧", True

        self._pop(user_id)
        reply = await self._run_action(pending.action, context, pending.takes_context)
        return reply, True

    async def _resolve_question(
        self, user_id: str, pending: PendingQuestion, text: str, context: Any
    ) -> tuple[str | None, bool]:
        if any(word in text for word in _SKIP_WORDS):
            self._pop(user_id)
            return "好，没关系", True
        if self._now() - pending.created_at > CONFIRM_WINDOW:
            self._pop(user_id)
            return "刚才那个问题超时啦，我们重新来吧", True

        self._pop(user_id)
        return await pending.answer(context, text), True


confirmer = Confirmer()
