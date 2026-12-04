"""单元测试：语音动作的人在回路确认与原因追问。"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.services import runtime_state as runtime_state_module
from app.voice.confirmer import Action, ConfirmationPrompt, Confirmer, action_prompt

T0 = datetime(2026, 11, 16, 8, 0, tzinfo=UTC)


@pytest.fixture()
def actions() -> list[str]:
    return []


def _action(log: list[str]) -> Action:
    async def run() -> str:
        log.append("done")
        return "已删除"

    return run


async def test_approve_executes_action(actions: list[str]) -> None:
    confirmer = Confirmer(now=lambda: T0)
    question = confirmer.begin("u1", action_prompt("删除", "七点的闹钟"), _action(actions))

    assert "确认" in question
    reply, handled = await confirmer.resolve("u1", "确认")

    assert handled is True
    assert reply == "已删除"
    assert actions == ["done"]
    assert not confirmer.has_pending("u1")


async def test_reject_does_not_execute(actions: list[str]) -> None:
    confirmer = Confirmer(now=lambda: T0)
    confirmer.begin("u1", action_prompt("删除", "七点的闹钟"), _action(actions))

    reply, handled = await confirmer.resolve("u1", "不用了")

    assert handled is True
    assert reply is not None and "不删" in reply
    assert actions == []


async def test_reject_runs_cancel_action(actions: list[str]) -> None:
    async def cancel() -> str:
        actions.append("cancel")
        return "好，直接开始"

    confirmer = Confirmer(now=lambda: T0)
    prompt = ConfirmationPrompt(question="要拆分吗？", cancel_reply="不用拆", cancel_action=cancel)
    confirmer.begin("u1", prompt, _action(actions))

    reply, handled = await confirmer.resolve("u1", "不用了")

    assert handled is True
    assert reply == "好，直接开始"
    assert actions == ["cancel"]


async def test_action_specific_reject_word(actions: list[str]) -> None:
    confirmer = Confirmer(now=lambda: T0)
    confirmer.begin("u1", action_prompt("删除", "七点的闹钟"), _action(actions))

    reply, handled = await confirmer.resolve("u1", "不删了")

    assert handled is True
    assert reply == "好，那先不删除啦"
    assert actions == []


async def test_non_delete_action_uses_its_own_wording(actions: list[str]) -> None:
    confirmer = Confirmer(now=lambda: T0)
    question = confirmer.begin("u1", action_prompt("取消", "语文作业任务"), _action(actions))

    assert question == "确认取消语文作业任务吗？"
    reply, handled = await confirmer.resolve("u1", "不要")

    assert handled is True
    assert reply == "好，那先不取消啦"
    assert actions == []


async def test_non_answer_keeps_pending(actions: list[str]) -> None:
    confirmer = Confirmer(now=lambda: T0)
    confirmer.begin("u1", action_prompt("删除", "七点的闹钟"), _action(actions))

    reply, handled = await confirmer.resolve("u1", "今天天气不错")

    assert handled is False
    assert reply is None
    assert confirmer.has_pending("u1")


async def test_timeout_clears_pending(actions: list[str]) -> None:
    now = T0
    confirmer = Confirmer(now=lambda: now)
    confirmer.begin("u1", action_prompt("删除", "七点的闹钟"), _action(actions))
    now = T0 + timedelta(minutes=2)

    reply, handled = await confirmer.resolve("u1", "确认")

    assert handled is True
    assert reply is not None and "超时" in reply
    assert actions == []


def test_pending_interaction_expires_without_user_reply(
    monkeypatch: pytest.MonkeyPatch, actions: list[str]
) -> None:
    clock = [100.0]
    monkeypatch.setattr(runtime_state_module.time, "monotonic", lambda: clock[0])
    confirmer = Confirmer(now=lambda: T0)
    confirmer.begin("u1", action_prompt("删除", "七点的闹钟"), _action(actions))

    assert runtime_state_module.runtime_state.has_pending_interaction("u1")
    clock[0] += 61
    assert not runtime_state_module.runtime_state.has_pending_interaction("u1")


async def test_question_answer_uses_context() -> None:
    answers: list[tuple[str, str]] = []

    async def save(context: Any, text: str) -> str:
        answers.append((str(context), text))
        return "好，我记下来啦"

    confirmer = Confirmer(now=lambda: T0)
    question = confirmer.ask("u1", "为什么不想做这个任务呀？", save)

    assert question == "为什么不想做这个任务呀？"
    reply, handled = await confirmer.resolve("u1", "太累了", context="db")

    assert handled is True
    assert reply == "好，我记下来啦"
    assert answers == [("db", "太累了")]
    assert not confirmer.has_pending("u1")


async def test_question_skip_does_not_call_answer() -> None:
    called = False

    async def save(context: Any, text: str) -> str:
        nonlocal called
        called = True
        return "好，我记下来啦"

    confirmer = Confirmer(now=lambda: T0)
    confirmer.ask("u1", "为什么不想做这个任务呀？", save)

    reply, handled = await confirmer.resolve("u1", "不想说")

    assert handled is True
    assert reply == "好，没关系"
    assert called is False
    assert not confirmer.has_pending("u1")
