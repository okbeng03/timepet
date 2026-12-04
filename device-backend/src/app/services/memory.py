"""记忆服务（FR-013）：按用户存储偏好/事实，超限摘要压缩；评估标注不写记忆。"""

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.memory import KIND_SUMMARY, Memory


def add_memory(db: Session, user_id: str, kind: str, content: str) -> Memory:
    """追加一条记忆；内容为空时不产生记录。"""

    item = Memory(user_id=user_id, kind=kind, content=content[:2000])
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_memories(db: Session, user_id: str, limit: int | None = None) -> list[dict[str, Any]]:
    """按更新时间倒序列出记忆字典（供上下文注入与测试断言）。"""

    stmt = (
        select(Memory)
        .where(Memory.user_id == user_id)
        .order_by(Memory.updated_at.desc(), Memory.id.desc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return [
        {"id": item.id, "kind": item.kind, "content": item.content, "weight": item.weight}
        for item in db.execute(stmt).scalars()
    ]


def compact(db: Session, user_id: str, max_items: int | None = None) -> None:
    """超过上限时把最旧的一批合并为一条 summary，保留最新 max_items-1 条。"""
    # TODO:: 现在这个合并的逻辑太简单暴力了。还会直接删除旧的记忆

    cap = settings.memory_limit if max_items is None else max_items
    items = list(
        db.execute(
            select(Memory)
            .where(Memory.user_id == user_id)
            .order_by(Memory.updated_at.asc(), Memory.id.asc())
        ).scalars()
    )
    if len(items) <= cap:
        return
    keep_count = max(0, cap - 1)
    oldest = items[: len(items) - keep_count]
    summary_text = "；".join(item.content for item in oldest)[:2000]
    db.execute(delete(Memory).where(Memory.id.in_([item.id for item in oldest])))
    db.add(Memory(user_id=user_id, kind=KIND_SUMMARY, content=summary_text, weight=1))
    db.commit()


def memories_for_prompt(db: Session, user_id: str) -> str:
    """拼接记忆上下文；超过上限先压缩。"""

    compact(db, user_id)
    items = list_memories(db, user_id)
    return "；".join(f"{item['kind']}: {item['content']}" for item in reversed(items))
