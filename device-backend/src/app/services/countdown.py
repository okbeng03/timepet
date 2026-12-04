"""Countdown 服务：任务/番茄阶段倒计时、归零、时长统计（FR-008/FR-009）。"""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import utcnow
from app.models.countdown import (
    PHASE_FOCUS,
    STATUS_CANCELLED,
    STATUS_FINISHED,
    STATUS_RUNNING,
    Countdown,
    remaining_seconds,
)
from app.models.task import Task


def create_countdown(
    db: Session,
    *,
    total_seconds: int,
    now: datetime | None = None,
    task_id: str | None = None,
    pomodoro_session_id: str | None = None,
    phase: str | None = None,
) -> Countdown:
    """每个任务/番茄阶段各建一个独立倒计时。"""

    start = now or utcnow()
    countdown = Countdown(
        task_id=task_id,
        pomodoro_session_id=pomodoro_session_id,
        phase=phase,
        total_seconds=total_seconds,
        started_at=start,
        ends_at=start + timedelta(seconds=total_seconds),
        status=STATUS_RUNNING,
    )
    db.add(countdown)
    db.commit()
    db.refresh(countdown)
    return countdown


def finish_countdown(db: Session, countdown: Countdown) -> Countdown:
    countdown.status = STATUS_FINISHED
    db.commit()
    db.refresh(countdown)
    return countdown


def cancel_countdown(
    db: Session, countdown: Countdown, *, now: datetime | None = None
) -> int:
    """取消倒计时并返回已参与秒数（参与分结算用）。"""

    moment = now or utcnow()
    end = min(moment, countdown.ends_at)
    participated = max(0.0, (end - countdown.started_at).total_seconds())
    countdown.status = STATUS_CANCELLED
    db.commit()
    db.refresh(countdown)
    return int(participated)


def running_for_task(db: Session, task_id: str) -> Countdown | None:
    return db.execute(
        select(Countdown)
        .where(Countdown.task_id == task_id, Countdown.status == STATUS_RUNNING)
        .order_by(Countdown.started_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def focused_seconds(db: Session, task_id: str) -> int:
    """统计任务累计番茄专注秒数；休息段不计入（FR-009/FR-014）。"""

    values = db.execute(
        select(Countdown.total_seconds).where(
            Countdown.task_id == task_id,
            Countdown.phase == PHASE_FOCUS,
        )
    ).scalars()
    return sum(int(value) for value in values)


def running_for_pomodoro(db: Session, session_id: str) -> Countdown | None:
    return db.execute(
        select(Countdown)
        .where(
            Countdown.pomodoro_session_id == session_id,
            Countdown.status == STATUS_RUNNING,
        )
        .order_by(Countdown.started_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def running_for_user(db: Session, user_id: str) -> Countdown | None:
    return db.execute(
        select(Countdown)
        .join(Task, Task.id == Countdown.task_id)
        .where(Task.user_id == user_id, Countdown.status == STATUS_RUNNING)
        .order_by(Countdown.started_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def to_payload(countdown: Countdown, *, now: datetime | None = None) -> dict[str, Any]:
    moment = now or utcnow()
    payload: dict[str, Any] = {
        "countdown_id": countdown.id,
        "remaining_seconds": remaining_seconds(countdown, moment),
        "total_seconds": countdown.total_seconds,
        "status": countdown.status,
    }
    if countdown.task_id:
        payload["task_id"] = countdown.task_id
    if countdown.pomodoro_session_id:
        payload["pomodoro_session_id"] = countdown.pomodoro_session_id
    if countdown.phase:
        payload["phase"] = countdown.phase
    return payload
