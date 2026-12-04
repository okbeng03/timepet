"""单元测试：WakeAttempt 记录与误/漏唤醒统计口径（T044，FR-030）。"""

from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.services.users import create_user
from app.services.wake_attempt import record_attempt, wake_attempt_stats


@pytest.fixture()
def user_id(db_session: Session) -> str:
    return create_user(db_session, name="小美", wake_word="小卡小卡").id


def test_record_attempt_persists_metadata(db_session: Session, user_id: str) -> None:
    attempt = record_attempt(
        db_session,
        user_id=user_id,
        matched_phrase="小卡小卡",
        utterance_text="小卡小卡现在几点",
        outcome="success",
    )

    assert attempt.id
    assert attempt.user_id == user_id
    assert attempt.matched_phrase == "小卡小卡"
    assert attempt.utterance_text == "小卡小卡现在几点"
    assert attempt.outcome == "success"
    assert attempt.created_at is not None


@pytest.mark.parametrize("outcome", ["success", "no_match", "false_accept", "ambiguous"])
def test_all_outcomes_are_recordable(
    db_session: Session, user_id: str, outcome: str
) -> None:
    record_attempt(
        db_session,
        user_id=user_id,
        matched_phrase="疑似语音",
        outcome=outcome,  # type: ignore[arg-type]
    )
    stats = wake_attempt_stats(db_session, user_id=user_id)
    assert stats[outcome] == 1


def test_stats_rates_follow_fr030(db_session: Session, user_id: str) -> None:
    for _ in range(3):
        record_attempt(
            db_session, user_id=user_id, matched_phrase="小卡小卡", outcome="success"
        )
    for _ in range(1):
        record_attempt(
            db_session, user_id=user_id, matched_phrase="今天吃什么", outcome="no_match"
        )
    for _ in range(2):
        record_attempt(
            db_session, user_id=user_id, matched_phrase="小卡", outcome="false_accept"
        )
    record_attempt(
        db_session, user_id=user_id, matched_phrase="两个词", outcome="ambiguous"
    )

    stats = wake_attempt_stats(db_session, user_id=user_id)

    # 误唤醒率 = false_accept / 待机期有效语音片段数（不含并发歧义）
    assert stats["false_accept_rate"] == pytest.approx(2 / 6)
    # 漏唤醒率 = no_match / (no_match + success)
    assert stats["miss_rate"] == pytest.approx(1 / 4)
    assert stats["ambiguous"] == 1


def test_stats_are_none_without_samples(db_session: Session, user_id: str) -> None:
    stats = wake_attempt_stats(db_session, user_id=user_id)

    assert stats["false_accept_rate"] is None
    assert stats["miss_rate"] is None


def test_stats_respect_user_and_time_filters(db_session: Session) -> None:
    first = create_user(db_session, name="小美", wake_word="小卡小卡")
    second = create_user(db_session, name="小刚", wake_word="皮皮鲁")

    record_attempt(
        db_session, user_id=first.id, matched_phrase="小卡小卡", outcome="success"
    )
    record_attempt(
        db_session, user_id=second.id, matched_phrase="皮皮鲁", outcome="no_match"
    )

    only_first = wake_attempt_stats(db_session, user_id=first.id)
    assert only_first["success"] == 1
    assert only_first["no_match"] == 0

    future = utcnow() + timedelta(days=1)
    assert wake_attempt_stats(db_session, since=future)["total"] == 0
