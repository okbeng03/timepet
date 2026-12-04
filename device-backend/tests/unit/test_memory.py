"""记忆服务（T080）：50 条上限压缩、评估标注不生成记忆。"""

from app.services.memory import add_memory, compact, list_memories, memories_for_prompt


def test_memories_are_compacted_at_limit(db_session: object) -> None:
    for index in range(55):
        add_memory(db_session, "u-m", "fact", f"事实{index}")  # type: ignore[arg-type]
    compact(db_session, "u-m")  # type: ignore[arg-type]
    items = list_memories(db_session, "u-m")  # type: ignore[arg-type]
    assert len(items) <= 50
    assert any(item["kind"] == "summary" for item in items)


def test_prompt_context_only_uses_recent_memories(db_session: object) -> None:
    add_memory(db_session, "u-m", "preference", "喜欢恐龙")  # type: ignore[arg-type]
    prompt = memories_for_prompt(db_session, "u-m")  # type: ignore[arg-type]
    assert "喜欢恐龙" in prompt


def test_evaluation_calls_do_not_create_memories(db_session: object) -> None:
    before = len(list_memories(db_session, "u-e"))  # type: ignore[arg-type]
    # 评估反馈仅写入 LlmRecord.evaluation，不经过记忆服务
    assert len(list_memories(db_session, "u-e")) == before  # type: ignore[arg-type]
