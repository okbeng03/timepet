"""会话窗口（T080）：间隔 ≤5 分钟且话题一致复用，否则关闭并摘要。"""

from datetime import timedelta

import pytest

from app.models.conversation_turn import ROLE_ASSISTANT, ROLE_USER, SOURCE_API
from app.services.conversation import (
    CONVERSATION_GAP_SECONDS,
    active_conversation,
    append_turn,
    close_conversation,
    history_context,
    recent_turns,
    resolve_conversation,
)


def test_same_topic_within_gap_reuses_conversation(db_session: object) -> None:
    first = resolve_conversation(db_session, "u-c", topic="chat")  # type: ignore[arg-type]
    second = resolve_conversation(db_session, "u-c", topic="chat")  # type: ignore[arg-type]
    assert second.id == first.id


def test_topic_change_closes_and_opens_new(db_session: object) -> None:
    first = resolve_conversation(db_session, "u-c", topic="chat")  # type: ignore[arg-type]
    second = resolve_conversation(db_session, "u-c", topic="qa")  # type: ignore[arg-type]
    assert second.id != first.id
    assert first.status == "closed"
    assert first.close_reason == "topic_change"


def test_gap_exceeded_creates_new_conversation(db_session: object) -> None:
    first = resolve_conversation(db_session, "u-c", topic="chat")  # type: ignore[arg-type]
    first.last_interaction_at -= timedelta(seconds=CONVERSATION_GAP_SECONDS + 1)
    second = resolve_conversation(db_session, "u-c", topic="chat")  # type: ignore[arg-type]
    assert second.id != first.id
    assert first.close_reason == "gap"
    assert first.summary


def test_manual_close_keeps_summary(db_session: object) -> None:
    conversation = resolve_conversation(db_session, "u-c", topic="qa")  # type: ignore[arg-type]
    close_conversation(conversation, reason="manual", summary="聊了天空的颜色")
    assert conversation.status == "closed"
    assert conversation.summary == "聊了天空的颜色"


def test_active_conversation_and_turn_history(
    db_session: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.conversation.settings.conversation_history_turns", 2)
    conversation = resolve_conversation(db_session, "u-c", topic="chat")  # type: ignore[arg-type]
    assert active_conversation(db_session, "u-c").id == conversation.id  # type: ignore[arg-type]

    for index in range(8):
        role = ROLE_USER if index % 2 == 0 else ROLE_ASSISTANT
        append_turn(
            db_session,  # type: ignore[arg-type]
            conversation,
            user_id="u-c",
            role=role,
            text=f"第{index}轮内容",
            source=SOURCE_API,
        )

    turns = recent_turns(db_session, conversation.id)  # type: ignore[arg-type]
    assert len(turns) <= 4
    assert conversation.summary and "第0轮内容" in conversation.summary
    context = history_context(db_session, conversation.id)  # type: ignore[arg-type]
    assert "摘要：" in context
    assert "用户：" in context and "TimePet：" in context
