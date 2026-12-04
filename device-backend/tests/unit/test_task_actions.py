"""单元测试：改期/延期复制、remark 问答、取消参与分（T060）。"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ValidationError
from app.models.countdown import PHASE_FOCUS, STATUS_FINISHED
from app.models.points import (
    REASON_TASK_EARLY_COMPLETE,
    REASON_TASK_FULL,
    REASON_TASK_MAKEUP,
    REASON_TASK_PARTICIPANT,
)
from app.models.task import (
    EXECUTION_POMODORO,
    EXECUTION_STANDARD,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_ENDED_UNCONFIRMED,
    STATUS_EXTENDED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_RESCHEDULED,
    STATUS_TIME_ENDED,
    transition_task,
)
from app.services import countdown as countdown_service
from app.services.points import get_points_summary
from app.services.tasks import (
    apply_task_split,
    cancel_task,
    complete_task,
    confirm_start,
    create_task,
    extend_task,
    finish_task_time,
    record_remark_answer,
    reschedule_task,
    timeout_unconfirmed,
)
from app.services.users import create_user

NOW = datetime(2026, 11, 9, 9, 0, 0)


@pytest.fixture()
def user_id(db_session: Session) -> str:
    return create_user(db_session, name="小美", wake_word="小卡小卡").id


@pytest.fixture()
def task(db_session: Session, user_id: str):  # type: ignore[no-untyped-def]
    created = create_task(
        db_session,
        user_id=user_id,
        name="写作业",
        duration_minutes=30,
        start_at=NOW,
        now=NOW,
    )
    transition_task(created, STATUS_REMINDER_UNCONFIRMED)
    return created


def test_create_task_validates_inputs(db_session: Session, user_id: str) -> None:
    with pytest.raises(ValidationError):
        create_task(db_session, user_id=user_id, name="", duration_minutes=30, now=NOW)
    with pytest.raises(ValidationError):
        create_task(db_session, user_id=user_id, name="写作业", duration_minutes=0, now=NOW)
    with pytest.raises(ValidationError):
        create_task(db_session, user_id=user_id, name="写作业", duration_minutes=181, now=NOW)


def test_points_value_follows_duration(db_session: Session, user_id: str) -> None:
    task = create_task(
        db_session, user_id=user_id, name="背书", duration_minutes=20, now=NOW
    )
    assert task.points_value == 20


def test_apply_task_split_switches_execution_mode(
    db_session: Session, task  # type: ignore[no-untyped-def]
) -> None:
    assert task.execution_mode == EXECUTION_STANDARD

    updated = apply_task_split(
        db_session, task, [{"name": "第一段", "minutes": 25}]
    )

    assert updated.execution_mode == EXECUTION_POMODORO
    assert updated.remark is not None
    assert updated.remark["action"] == "split"
    assert updated.remark["suggestions"] == [{"name": "第一段", "minutes": 25}]


def test_confirm_start_pomodoro_creates_linked_session(
    db_session: Session, user_id: str
) -> None:
    task = create_task(
        db_session, user_id=user_id, name="写作业", duration_minutes=60, start_at=NOW, now=NOW
    )
    apply_task_split(db_session, task, [{"name": "第一段", "minutes": 25}])

    countdown = confirm_start(db_session, task.id, now=NOW)

    assert countdown.pomodoro_session_id is not None
    assert countdown.phase == PHASE_FOCUS
    assert countdown.task_id == task.id
    assert countdown.total_seconds == 25 * 60
    db_session.refresh(task)
    assert task.status == STATUS_IN_PROGRESS


def test_reschedule_copies_new_record(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    new_task = reschedule_task(
        db_session,
        task.id,
        new_start_at=NOW + timedelta(days=1),
        remark_answer="明天再写",
    )

    assert task.status == STATUS_RESCHEDULED
    assert new_task.id != task.id
    assert new_task.parent_task_id == task.id
    assert new_task.status == STATUS_PENDING
    assert new_task.start_at == NOW + timedelta(days=1)
    assert task.remark is not None
    assert task.remark["answer"] == "明天再写"
    assert "为什么" in str(task.remark["question"])


def test_extend_copies_with_added_minutes(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    transition_task(task, STATUS_TIME_ENDED)

    extended_at = NOW + timedelta(minutes=30)
    new_task = extend_task(db_session, task.id, added_minutes=10, now=extended_at)

    assert task.status == STATUS_EXTENDED
    assert new_task.parent_task_id == task.id
    assert new_task.duration_minutes == 10
    assert new_task.points_value == 10
    assert new_task.status == STATUS_IN_PROGRESS

    countdown = countdown_service.running_for_task(db_session, new_task.id)
    assert countdown is not None
    assert countdown.total_seconds == 10 * 60
    assert countdown.ends_at == extended_at + timedelta(minutes=10)


def test_cancel_awards_participation_points(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    assert task.status == STATUS_IN_PROGRESS

    cancelled, awarded = cancel_task(
        db_session, task.id, remark_answer="不想写了", now=NOW + timedelta(minutes=10)
    )

    assert cancelled.status == STATUS_CANCELLED
    # 满分 30，参与 10/30 分钟，参与分 = 30 × 60% × (10/30) = 6
    assert awarded == 6


def test_record_remark_answer_updates_existing_question(
    db_session: Session, task, user_id: str  # type: ignore[no-untyped-def]
) -> None:
    cancelled, _ = cancel_task(db_session, task.id, now=NOW)
    assert cancelled.remark is not None
    assert cancelled.remark["answer"] is None

    updated = record_remark_answer(
        db_session,
        task.id,
        action="cancel",
        answer="太累了",
        user_id=user_id,
        now=NOW + timedelta(minutes=1),
    )

    assert updated is not None
    assert updated.remark is not None
    assert updated.remark["answer"] == "太累了"
    assert updated.remark["answered_at"] == (NOW + timedelta(minutes=1)).isoformat()


def test_record_remark_answer_rejects_wrong_user(
    db_session: Session, task  # type: ignore[no-untyped-def]
) -> None:
    cancel_task(db_session, task.id, now=NOW)

    updated = record_remark_answer(
        db_session, task.id, action="cancel", answer="太累了", user_id="other"
    )

    assert updated is None


def test_complete_awards_full_points(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    transition_task(task, STATUS_TIME_ENDED)

    completed, awarded, ancestor_makeup = complete_task(
        db_session, task.id, now=NOW + timedelta(minutes=31)
    )

    assert completed.status == STATUS_COMPLETED
    assert awarded == 30
    assert ancestor_makeup == 0
    summary = get_points_summary(db_session, user_id=task.user_id)
    assert summary["recent_records"][0]["reason"] == REASON_TASK_FULL


def test_early_completion_stops_countdown_and_awards_full_points(
    db_session: Session, task
) -> None:  # type: ignore[no-untyped-def]
    countdown = confirm_start(db_session, task.id, now=NOW)
    assert task.status == STATUS_IN_PROGRESS

    completed, awarded, ancestor_makeup = complete_task(
        db_session, task.id, now=NOW + timedelta(minutes=10)
    )

    assert completed.status == STATUS_COMPLETED
    assert awarded == 30
    assert ancestor_makeup == 0
    db_session.refresh(countdown)
    assert countdown.status == STATUS_FINISHED
    assert countdown_service.running_for_task(db_session, task.id) is None
    summary = get_points_summary(db_session, user_id=task.user_id)
    assert summary["recent_records"][0]["reason"] == REASON_TASK_EARLY_COMPLETE


def test_makeup_completion_only_tops_up_difference(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    finish_task_time(db_session, task, now=NOW + timedelta(minutes=30))
    assert task.status == STATUS_TIME_ENDED

    assert timeout_unconfirmed(db_session, task.id, now=NOW + timedelta(minutes=36)) == 0
    assert task.status == STATUS_ENDED_UNCONFIRMED

    completed, awarded, ancestor_makeup = complete_task(
        db_session, task.id, now=NOW + timedelta(minutes=40)
    )

    assert completed.status == STATUS_COMPLETED
    assert awarded == 30 - 18  # 参与分 30×60% = 18，补足差额 12
    assert ancestor_makeup == 0
    summary = get_points_summary(db_session, user_id=task.user_id)
    assert summary["recent_records"][0]["reason"] == REASON_TASK_MAKEUP


def test_time_ended_settles_participation_points(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)

    awarded = finish_task_time(db_session, task, now=NOW + timedelta(minutes=30))

    assert task.status == STATUS_TIME_ENDED
    assert awarded == 30 * 0.6
    summary = get_points_summary(db_session, user_id=task.user_id)
    assert summary["recent_records"][0]["reason"] == REASON_TASK_PARTICIPANT


def test_extended_ancestor_makeup_when_new_task_completed(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    assert finish_task_time(db_session, task, now=NOW + timedelta(minutes=30)) == 18

    extension = extend_task(
        db_session, task.id, added_minutes=10, now=NOW + timedelta(minutes=30)
    )

    completed, awarded, ancestor_makeup = complete_task(
        db_session, extension.id, now=NOW + timedelta(minutes=40)
    )

    assert completed.status == STATUS_COMPLETED
    assert awarded == 10
    assert ancestor_makeup == 30 - 18
    summary = get_points_summary(db_session, user_id=task.user_id)
    assert summary["points_total"] == 40


def test_extended_ancestor_no_makeup_when_new_task_cancelled(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    finish_task_time(db_session, task, now=NOW + timedelta(minutes=30))

    extension = extend_task(
        db_session, task.id, added_minutes=10, now=NOW + timedelta(minutes=30)
    )
    cancel_task(db_session, extension.id, now=NOW + timedelta(minutes=35))

    summary = get_points_summary(db_session, user_id=task.user_id)
    assert all(record["reason"] != REASON_TASK_MAKEUP for record in summary["recent_records"])
    assert summary["points_total"] < 40


def test_multi_level_extension_makeup_not_over_awarded(db_session: Session, task) -> None:  # type: ignore[no-untyped-def]
    confirm_start(db_session, task.id, now=NOW)
    assert finish_task_time(db_session, task, now=NOW + timedelta(minutes=30)) == 18

    ext1 = extend_task(db_session, task.id, added_minutes=10, now=NOW + timedelta(minutes=30))
    assert finish_task_time(db_session, ext1, now=NOW + timedelta(minutes=40)) == 6

    ext2 = extend_task(db_session, ext1.id, added_minutes=5, now=NOW + timedelta(minutes=40))

    completed, awarded, ancestor_makeup = complete_task(
        db_session, ext2.id, now=NOW + timedelta(minutes=45)
    )

    assert completed.status == STATUS_COMPLETED
    assert awarded == 5
    assert ancestor_makeup == (30 - 18) + (10 - 6)
    summary = get_points_summary(db_session, user_id=task.user_id)
    assert summary["points_total"] == 45
