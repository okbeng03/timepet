"""积分规则（T095）：时长映射、参与分、补足幂等、用户隔离、管理员扣分。"""

from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ValidationError
from app.models.base import utcnow
from app.models.points import (
    REASON_ADMIN_ADJUST,
    REASON_TASK_FULL,
    PointsRecord,
    PointsRule,
)
from app.models.task import STATUS_PENDING, Task
from app.services.points import (
    adjust_points,
    award_full,
    award_participation,
    current_balance,
    earned_for_task,
    points_for_duration,
)
from app.services.users import create_user


def _user(db: Session, name: str, wake_word: str):
    return create_user(db, name=name, wake_word=wake_word)


def _task(db: Session, user_id: str, minutes: int, points: int) -> Task:
    task = Task(
        user_id=user_id,
        name="写作业",
        duration_minutes=minutes,
        start_at=utcnow(),
        points_value=points,
        status=STATUS_PENDING,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def test_default_points_for_duration_has_no_difficulty_dimension() -> None:
    assert points_for_duration(30) == 30
    assert points_for_duration(60) == 60


def test_points_rule_overrides_mapping(db_session: Session) -> None:
    db_session.add(PointsRule(duration_minutes=30, points=45, streak_bonus=0))
    db_session.commit()

    assert points_for_duration(30, db=db_session) == 45
    assert points_for_duration(60, db=db_session) == 60


def test_streak_bonus_uses_consecutive_days(db_session: Session) -> None:
    user = _user(db_session, "小满", "满满满")
    db_session.add(PointsRule(duration_minutes=30, points=40, streak_bonus=10))
    for days_ago in (0, 1):
        db_session.add(
            PointsRecord(
                user_id=user.id,
                delta=40,
                reason=REASON_TASK_FULL,
                balance_after=40 * (2 - days_ago),
                created_at=utcnow() - timedelta(days=days_ago),
            )
        )
    db_session.commit()

    assert points_for_duration(30, db=db_session, user_id=user.id) == 50
    other = _user(db_session, "小星", "星星星")
    assert points_for_duration(30, db=db_session, user_id=other.id) == 40


def test_full_award_is_idempotent(db_session: Session) -> None:
    user = _user(db_session, "小满", "满满满")
    task = _task(db_session, user.id, 30, 30)

    assert award_full(db_session, task) == 30
    assert award_full(db_session, task) == 0
    assert earned_for_task(db_session, task.id) == 30
    assert current_balance(db_session, user.id) == 30


def test_participation_ratio(db_session: Session) -> None:
    user = _user(db_session, "小满", "满满满")
    task = _task(db_session, user.id, 30, 30)

    awarded = award_participation(db_session, task, participated_seconds=30 * 60 / 2)

    assert awarded == 9
    assert current_balance(db_session, user.id) == 9


def test_users_are_isolated(db_session: Session) -> None:
    first = _user(db_session, "小满", "满满满")
    second = _user(db_session, "小星", "星星星")
    task = _task(db_session, first.id, 10, 10)

    award_full(db_session, task)

    assert current_balance(db_session, first.id) == 10
    assert current_balance(db_session, second.id) == 0


def test_admin_adjust_only_accepts_negative_delta(db_session: Session) -> None:
    user = _user(db_session, "小满", "满满满")
    award_full(db_session, _task(db_session, user.id, 10, 10))

    record = adjust_points(db_session, user_id=user.id, delta=-4)

    assert record.reason == REASON_ADMIN_ADJUST
    assert record.delta == -4
    assert current_balance(db_session, user.id) == 6
    with pytest.raises(ValidationError):
        adjust_points(db_session, user_id=user.id, delta=1)
