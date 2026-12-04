"""番茄钟服务：每段专注/休息各一个独立倒计时（FR-009）。"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.models.base import utcnow
from app.models.countdown import PHASE_BREAK, PHASE_FOCUS, STATUS_FINISHED, Countdown
from app.models.pomodoro import (
    STATUS_BREAKING,
    STATUS_FOCUSING,
    PomodoroSession,
)
from app.models.pomodoro import (
    STATUS_FINISHED as SESSION_FINISHED,
)
from app.services import countdown as countdown_service

FOCUS_MIN_MINUTES = 1
FOCUS_MAX_MINUTES = 180


def start_pomodoro(
    db: Session,
    *,
    user_id: str,
    task_id: str | None = None,
    focus_minutes: int = 25,
    break_minutes: int = 5,
    now: datetime | None = None,
) -> tuple[PomodoroSession, Countdown]:
    if not FOCUS_MIN_MINUTES <= focus_minutes <= FOCUS_MAX_MINUTES:
        raise ValidationError("专注时长要在 1 到 180 分钟之间哦")
    if not FOCUS_MIN_MINUTES <= break_minutes <= FOCUS_MAX_MINUTES:
        raise ValidationError("休息时长要在 1 到 180 分钟之间哦")

    moment = now or utcnow()
    session = PomodoroSession(
        user_id=user_id,
        task_id=task_id,
        focus_minutes=focus_minutes,
        break_minutes=break_minutes,
        rounds_completed=0,
        status=STATUS_FOCUSING,
        started_at=moment,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    countdown = countdown_service.create_countdown(
        db,
        total_seconds=focus_minutes * 60,
        now=moment,
        task_id=session.task_id,
        pomodoro_session_id=session.id,
        phase=PHASE_FOCUS,
    )
    return session, countdown


def get_session(db: Session, session_id: str) -> PomodoroSession:
    session = db.get(PomodoroSession, session_id)
    if session is None:
        raise NotFoundError("没有找到这个番茄钟")
    return session


def stop_pomodoro(
    db: Session, *, session_id: str, now: datetime | None = None
) -> int:
    moment = now or utcnow()
    session = get_session(db, session_id)
    countdown = countdown_service.running_for_pomodoro(db, session.id)
    if countdown is not None:
        countdown_service.cancel_countdown(db, countdown, now=moment)
    session.status = SESSION_FINISHED
    db.commit()
    db.refresh(session)
    return session.rounds_completed


def advance_pomodoro(
    db: Session, session: PomodoroSession, *, now: datetime | None = None
) -> tuple[PomodoroSession, Countdown]:
    """当前阶段结束 → 切到下一阶段；休息结束累计一轮。"""

    moment = now or utcnow()
    current = countdown_service.running_for_pomodoro(db, session.id)
    if current is not None:
        current.status = STATUS_FINISHED
        db.commit()

    if session.status == STATUS_BREAKING:
        session.rounds_completed += 1
        session.status = STATUS_FOCUSING
        phase = PHASE_FOCUS
        minutes = session.focus_minutes
    else:
        session.status = STATUS_BREAKING
        phase = PHASE_BREAK
        minutes = session.break_minutes

    countdown = countdown_service.create_countdown(
        db,
        total_seconds=minutes * 60,
        now=moment,
        task_id=session.task_id,
        pomodoro_session_id=session.id,
        phase=phase,
    )
    db.commit()
    db.refresh(session)
    return session, countdown


def pomodoro_payload(
    session: PomodoroSession, countdown: Countdown, *, now: datetime | None = None
) -> dict[str, Any]:
    return {
        "pomodoro_session_id": session.id,
        "phase": countdown.phase,
        "remaining_seconds": countdown_service.to_payload(countdown, now=now)[
            "remaining_seconds"
        ],
        "round": session.rounds_completed + 1,
    }


def active_session(db: Session, user_id: str) -> PomodoroSession | None:
    return db.execute(
        select(PomodoroSession)
        .where(
            PomodoroSession.user_id == user_id,
            PomodoroSession.status.in_([STATUS_FOCUSING, STATUS_BREAKING]),
        )
        .order_by(PomodoroSession.started_at.desc())
        .limit(1)
    ).scalar_one_or_none()
