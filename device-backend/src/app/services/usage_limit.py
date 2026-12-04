"""每日聊天限额（FR-027）：次数/时长双维度、零点重置、时间管理不受限。"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.errors import ChatLimitReachedError
from app.models.base import utc_naive_to_local, utcnow
from app.models.usage_limit import DEFAULT_CLOSING_SCRIPT, UsageLimit
from app.services.sync_hooks import enqueue_usage_usage

# TODO:: 是不是只限制闲聊、search、qa
CHAT_CAPABILITIES = frozenset({"chat", "qa", "search", "task_split"})


def get_or_create_limit(db: Session, user_id: str) -> UsageLimit:
    """读取或初始化用户限额；字段为 null 表示不限制。"""

    limit = db.get(UsageLimit, user_id)
    if limit is None:
        limit = UsageLimit(user_id=user_id, reset_date=utc_naive_to_local(utcnow()).date())
        db.add(limit)
        db.commit()
        db.refresh(limit)
    return limit


def reset_if_new_day(limit: UsageLimit, now: datetime | None = None) -> UsageLimit:
    """跨零点时清零当日用量（配置本身保留）。"""

    today = utc_naive_to_local(now or utcnow()).date()
    if limit.reset_date != today:
        limit.used_count_today = 0
        limit.used_seconds_today = 0
        limit.reset_date = today
        session = object_session(limit)
        if session is not None:
            session.commit()
    return limit


def is_chat_capability(capability: str) -> bool:
    """时间管理类意图不受聊天限额约束（FR-027）。"""

    return capability in CHAT_CAPABILITIES


def check_limit(limit: UsageLimit, *, now: datetime | None = None) -> None:
    """达限抛出儿童可读错误；未配置即不限制。"""

    reset_if_new_day(limit, now)
    count_limit = limit.daily_chat_count
    seconds_limit = limit.daily_chat_seconds
    reached = (count_limit is not None and limit.used_count_today >= count_limit) or (
        seconds_limit is not None and limit.used_seconds_today >= seconds_limit
    )
    if reached:
        raise ChatLimitReachedError(limit.closing_script or DEFAULT_CLOSING_SCRIPT)


def consume(limit: UsageLimit, *, seconds: int = 0, count: int = 1) -> None:
    """累加用量并持久化，作为断网恢复后的同步水位。"""

    limit.used_seconds_today += max(0, seconds)
    limit.used_count_today += max(0, count)
    session = object_session(limit)
    if session is not None:
        session.commit()
        enqueue_usage_usage(session, limit)


def usage_snapshot(db: Session, user_id: str) -> dict[str, Any]:
    """供 `/api/state` 与 WS `chat_limit` 使用的精简视图。"""

    limit = get_or_create_limit(db, user_id)
    reset_if_new_day(limit)
    return {
        "reached": (
            (
                limit.daily_chat_count is not None
                and limit.used_count_today >= limit.daily_chat_count
            )
            or (
                limit.daily_chat_seconds is not None
                and limit.used_seconds_today >= limit.daily_chat_seconds
            )
        ),
        "remaining": (
            None
            if limit.daily_chat_count is None
            else max(0, limit.daily_chat_count - limit.used_count_today)
        ),
    }


def all_limits(db: Session) -> list[UsageLimit]:
    return list(db.execute(select(UsageLimit)).scalars())
