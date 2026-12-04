"""单元测试：Task 九态状态机（非法迁移、结束未确认超时，T058）。"""

from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.task import (
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_ENDED_UNCONFIRMED,
    STATUS_EXTENDED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_RESCHEDULED,
    STATUS_TIME_ENDED,
    InvalidTaskTransition,
    can_transition,
    transition_task,
)
from app.services.tasks import create_task
from app.services.users import create_user


@pytest.fixture()
def user_id(db_session: Session) -> str:
    return create_user(db_session, name="小美", wake_word="小卡小卡").id


@pytest.fixture()
def task(db_session: Session, user_id: str):  # type: ignore[no-untyped-def]
    return create_task(
        db_session,
        user_id=user_id,
        name="写作业",
        duration_minutes=30,
        start_at=utcnow(),
    )


def test_can_transition_matrix() -> None:
    assert can_transition(STATUS_PENDING, STATUS_REMINDER_UNCONFIRMED)
    assert can_transition(STATUS_REMINDER_UNCONFIRMED, STATUS_IN_PROGRESS)
    assert can_transition(STATUS_IN_PROGRESS, STATUS_TIME_ENDED)
    assert can_transition(STATUS_IN_PROGRESS, STATUS_COMPLETED)
    assert can_transition(STATUS_TIME_ENDED, STATUS_COMPLETED)
    assert can_transition(STATUS_TIME_ENDED, STATUS_EXTENDED)
    assert can_transition(STATUS_ENDED_UNCONFIRMED, STATUS_COMPLETED)
    assert not can_transition(STATUS_PENDING, STATUS_COMPLETED)
    assert not can_transition(STATUS_COMPLETED, STATUS_TIME_ENDED)


def test_illegal_transition_keeps_status(task) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InvalidTaskTransition):
        transition_task(task, STATUS_COMPLETED)
    assert task.status == STATUS_PENDING


def test_reschedule_and_cancel_only_from_reminder_unconfirmed(task) -> None:  # type: ignore[no-untyped-def]
    transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    assert can_transition(task.status, STATUS_RESCHEDULED)
    assert can_transition(task.status, STATUS_CANCELLED)

    transition_task(task, STATUS_IN_PROGRESS)
    assert not can_transition(task.status, STATUS_RESCHEDULED)


def test_time_ended_timeout_goes_to_ended_unconfirmed(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    from app.services.tasks import confirm_start, finish_task_time, timeout_unconfirmed

    transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    countdown = confirm_start(db_session, task.id, now=utcnow())
    assert finish_task_time(db_session, task, now=countdown.ends_at) > 0

    awarded = timeout_unconfirmed(
        db_session, task.id, now=countdown.ends_at + timedelta(minutes=5)
    )

    assert task.status == STATUS_ENDED_UNCONFIRMED
    assert awarded == 0
