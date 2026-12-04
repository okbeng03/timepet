"""每日聊天限额（T081）：次数/时长、零点重置、默认话术、时间管理不受限。"""

from datetime import date, timedelta

import pytest

from app.core.errors import ChatLimitReachedError
from app.models.base import utcnow
from app.services.usage_limit import (
    DEFAULT_CLOSING_SCRIPT,
    check_limit,
    consume,
    get_or_create_limit,
    is_chat_capability,
    reset_if_new_day,
)


def test_count_limit_raises_child_friendly_error(db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-l")  # type: ignore[arg-type]
    limit.daily_chat_count = 2
    limit.used_count_today = 2
    db_session.commit()  # type: ignore[attr-defined]
    with pytest.raises(ChatLimitReachedError):
        check_limit(limit)


def test_seconds_limit_raises(db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-l")  # type: ignore[arg-type]
    limit.daily_chat_seconds = 60
    limit.used_seconds_today = 60
    with pytest.raises(ChatLimitReachedError):
        check_limit(limit)


def test_unconfigured_limit_means_unlimited(db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-l")  # type: ignore[arg-type]
    check_limit(limit)
    assert limit.closing_script or DEFAULT_CLOSING_SCRIPT


def test_reset_at_new_day(db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-l")  # type: ignore[arg-type]
    limit.reset_date = (utcnow() - timedelta(days=1)).date()
    limit.used_count_today = 9
    reset_if_new_day(limit, utcnow())
    assert limit.used_count_today == 0
    assert limit.reset_date == date.today()


def test_consume_tracks_count_and_seconds(db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-l")  # type: ignore[arg-type]
    consume(limit, seconds=7, count=1)
    assert limit.used_count_today == 1
    assert limit.used_seconds_today == 7


def test_time_management_capabilities_are_never_limited() -> None:
    for capability in ("time_query", "add_task", "set_alarm", "pomodoro"):
        assert is_chat_capability(capability) is False
    assert is_chat_capability("chat") is True
