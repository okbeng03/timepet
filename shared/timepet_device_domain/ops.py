"""device 领域管理操作：由共享库直接执行，带审计与操作者。"""

from datetime import datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from timepet_core.audit import record_audit
from timepet_core.database import utcnow
from timepet_core.events import enqueue_event

from .alarm import Alarm
from .countdown import Countdown
from .points import REASON_ADMIN_ADJUST, REASON_TASK_PARTICIPANT, PointsRecord
from .task import (
    EXECUTION_STANDARD,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_EXTENDED,
    STATUS_PENDING,
    STATUS_RESCHEDULED,
    Task,
)
from .usage_limit import UsageLimit
from .user import User
from .wake_attempt import WakeAttempt

TERMINAL_STATUSES = {STATUS_COMPLETED, STATUS_CANCELLED, STATUS_EXTENDED, STATUS_RESCHEDULED}
REPEAT_RULES = {"once", "daily", "weekday", "weekend"}
PARTICIPATION_RATE = 0.6


def _get_task(db: Session, task_id: str) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.deleted_at is not None:
        raise ValueError("任务不存在")
    return task


def _get_alarm(db: Session, alarm_id: str) -> Alarm:
    alarm = db.get(Alarm, alarm_id)
    if alarm is None or alarm.deleted_at is not None:
        raise ValueError("闹钟不存在")
    return alarm


def _award_participation(db: Session, task: Task, actor: str, now: datetime) -> int:
    countdown = db.scalar(
        select(Countdown).where(Countdown.task_id == task.id, Countdown.status == "running")
    )
    if countdown is None:
        return 0
    started = countdown.started_at or now
    ended = min(now, countdown.ends_at or now)
    countdown.status = "cancelled"
    countdown.ends_at = ended
    participated = max(0.0, (ended - started).total_seconds())
    planned = max(1.0, task.duration_minutes * 60.0)
    points = int(round(task.points_value * PARTICIPATION_RATE * min(1.0, participated / planned)))
    if points <= 0:
        return 0
    user = db.get(User, task.user_id)
    if user is None:
        return 0
    balance = max(0, int(user.points_total) + points)
    record = PointsRecord(
        user_id=task.user_id,
        task_id=task.id,
        delta=points,
        reason=REASON_TASK_PARTICIPANT,
        balance_after=balance,
        created_by=actor,
        modified_by=actor,
    )
    user.points_total = balance
    db.add(record)
    return points


def admin_create_task(
    db: Session,
    *,
    user_id: str,
    name: str,
    duration_minutes: int,
    start_at: datetime,
    execution_mode: str = EXECUTION_STANDARD,
    reason: str = "后台创建",
    actor: str,
) -> dict[str, Any]:
    if db.get(User, user_id) is None:
        raise ValueError("用户不存在")
    if not 1 <= int(duration_minutes) <= 180:
        raise ValueError("任务时长需在 1–180 分钟之间")
    task = Task(
        user_id=user_id,
        name=name,
        duration_minutes=int(duration_minutes),
        start_at=start_at,
        points_value=int(duration_minutes),
        status=STATUS_PENDING,
        execution_mode=execution_mode,
        created_by=actor,
        modified_by=actor,
    )
    db.add(task)
    db.flush()
    record_audit(
        db,
        entity_type="task",
        entity_id=task.id,
        action="create",
        actor=actor,
        after={"name": name, "duration_minutes": duration_minutes, "start_at": start_at},
        reason=reason,
    )
    enqueue_event(db, event_type="status_summary", payload={"user_id": user_id}, user_id=user_id)
    db.commit()
    db.refresh(task)
    return {"id": task.id, "name": task.name, "duration_minutes": task.duration_minutes}


def admin_cancel_task(db: Session, *, task_id: str, reason: str, actor: str) -> dict[str, Any]:
    task = _get_task(db, task_id)
    if task.status in TERMINAL_STATUSES:
        raise ValueError("任务已结束，不能取消")
    now = utcnow()
    awarded = _award_participation(db, task, actor, now)
    before = {"status": task.status, "remark": task.remark}
    task.status = STATUS_CANCELLED
    task.remark = {"action": "admin_cancel", "answer": reason, "created_at": now.isoformat()}
    task.modified_by = actor
    record_audit(
        db,
        entity_type="task",
        entity_id=task.id,
        action="cancel",
        actor=actor,
        before=before,
        after={"status": STATUS_CANCELLED, "points_awarded": awarded},
        reason=reason,
    )
    enqueue_event(
        db, event_type="status_summary", payload={"user_id": task.user_id}, user_id=task.user_id
    )
    db.commit()
    db.refresh(task)
    return {"id": task.id, "status": task.status, "points_awarded": awarded}


def admin_delete_task(db: Session, *, task_id: str, reason: str, actor: str) -> dict[str, Any]:
    task = _get_task(db, task_id)
    before = {"name": task.name, "status": task.status}
    task.deleted_at = utcnow()
    task.deleted_by = actor
    task.modified_by = actor
    record_audit(
        db,
        entity_type="task",
        entity_id=task.id,
        action="delete",
        actor=actor,
        before=before,
        after={"deleted": True},
        reason=reason,
    )
    enqueue_event(
        db, event_type="status_summary", payload={"user_id": task.user_id}, user_id=task.user_id
    )
    db.commit()
    return {"id": task.id, "deleted": True}


def _next_trigger_utc(trigger_time: Any, repeat_rule: str, after: datetime) -> datetime | None:
    from datetime import timedelta

    from timepet_core.database import local_to_utc_naive, utc_naive_to_local

    local_after = utc_naive_to_local(after)
    for offset in range(8):
        day = local_after.date() + timedelta(days=offset)
        candidate = datetime.combine(day, trigger_time)
        if candidate < local_after:
            continue
        if repeat_rule == "weekday" and candidate.weekday() >= 5:
            continue
        if repeat_rule == "weekend" and candidate.weekday() < 5:
            continue
        return local_to_utc_naive(candidate)
    return None


def admin_set_alarm_enabled(
    db: Session, *, alarm_id: str, enabled: bool, reason: str, actor: str
) -> dict[str, Any]:
    alarm = _get_alarm(db, alarm_id)
    before = {"enabled": alarm.enabled, "next_trigger_at": alarm.next_trigger_at}
    alarm.enabled = enabled
    alarm.next_trigger_at = (
        _next_trigger_utc(alarm.trigger_time, alarm.repeat_rule, utcnow()) if enabled else None
    )
    alarm.modified_by = actor
    record_audit(
        db,
        entity_type="alarm",
        entity_id=alarm.id,
        action="enable" if enabled else "disable",
        actor=actor,
        before=before,
        after={"enabled": enabled, "next_trigger_at": alarm.next_trigger_at},
        reason=reason,
    )
    enqueue_event(
        db, event_type="status_summary", payload={"user_id": alarm.user_id}, user_id=alarm.user_id
    )
    db.commit()
    db.refresh(alarm)
    return {"id": alarm.id, "enabled": alarm.enabled}


def admin_delete_alarm(
    db: Session, *, alarm_id: str, reason: str, actor: str
) -> dict[str, Any]:
    alarm = _get_alarm(db, alarm_id)
    before = {"trigger_time": alarm.trigger_time, "enabled": alarm.enabled}
    alarm.deleted_at = utcnow()
    alarm.deleted_by = actor
    alarm.modified_by = actor
    record_audit(
        db,
        entity_type="alarm",
        entity_id=alarm.id,
        action="delete",
        actor=actor,
        before=before,
        after={"deleted": True},
        reason=reason,
    )
    enqueue_event(
        db, event_type="status_summary", payload={"user_id": alarm.user_id}, user_id=alarm.user_id
    )
    db.commit()
    return {"id": alarm.id, "deleted": True}


def admin_adjust_points(
    db: Session,
    *,
    record_id: str,
    target_delta: int,
    reason: str,
    actor: str,
) -> dict[str, Any]:
    record = db.get(PointsRecord, record_id)
    if record is None or record.deleted_at is not None:
        raise ValueError("积分记录不存在")
    diff = int(target_delta) - int(record.delta)
    user = db.get(User, record.user_id)
    if user is None:
        raise ValueError("用户不存在")
    balance = max(0, int(user.points_total) + diff)
    adjustment = PointsRecord(
        user_id=record.user_id,
        task_id=record.task_id,
        delta=diff,
        reason=REASON_ADMIN_ADJUST,
        balance_after=balance,
        created_by=actor,
        modified_by=actor,
    )
    user.points_total = balance
    user.modified_by = actor
    db.add(adjustment)
    record_audit(
        db,
        entity_type="points_record",
        entity_id=record.id,
        action="adjust",
        actor=actor,
        before={"delta": record.delta, "points_total": int(user.points_total) - diff},
        after={"delta": target_delta, "points_total": balance},
        reason=reason,
    )
    enqueue_event(
        db,
        event_type="points",
        payload={
            "delta": diff,
            "balance_after": balance,
            "level": int(user.level),
            "reason": REASON_ADMIN_ADJUST,
            "task_id": record.task_id,
        },
        user_id=record.user_id,
    )
    db.commit()
    db.refresh(adjustment)
    return {
        "adjustment_id": adjustment.id,
        "original_id": record.id,
        "delta": adjustment.delta,
        "target_delta": target_delta,
        "balance_after": balance,
    }


def admin_create_alarm(
    db: Session,
    *,
    user_id: str,
    trigger_time: time,
    repeat_rule: str = "once",
    actor: str,
) -> dict[str, Any]:
    if repeat_rule not in REPEAT_RULES:
        raise ValueError("重复规则不合法")
    alarm = Alarm(
        user_id=user_id,
        trigger_time=trigger_time,
        repeat_rule=repeat_rule,
        enabled=True,
        created_by=actor,
        modified_by=actor,
    )
    db.add(alarm)
    db.flush()
    record_audit(
        db,
        entity_type="alarm",
        entity_id=alarm.id,
        action="create",
        actor=actor,
        after={"trigger_time": trigger_time.strftime("%H:%M"), "repeat_rule": repeat_rule},
    )
    enqueue_event(db, event_type="status_summary", payload={"user_id": user_id}, user_id=user_id)
    db.commit()
    db.refresh(alarm)
    return {"id": alarm.id, "time_str": trigger_time.strftime("%H:%M"), "enabled": alarm.enabled}


def admin_add_points(
    db: Session, *, user_id: str, delta: int, reason: str, actor: str
) -> dict[str, Any]:
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("用户不存在")
    balance = max(0, int(user.points_total) + int(delta))
    record = PointsRecord(
        user_id=user_id,
        delta=int(delta),
        reason=REASON_ADMIN_ADJUST,
        balance_after=balance,
        created_by=actor,
        modified_by=actor,
    )
    user.points_total = balance
    db.add(record)
    db.flush()
    record_audit(
        db,
        entity_type="points_record",
        entity_id=record.id,
        action="create",
        actor=actor,
        after={"delta": delta, "reason": reason},
    )
    enqueue_event(
        db,
        event_type="points",
        payload={
            "delta": int(delta),
            "balance_after": balance,
            "level": int(user.level),
            "reason": REASON_ADMIN_ADJUST,
            "task_id": None,
        },
        user_id=user_id,
    )
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "user_id": user_id,
        "delta": record.delta,
        "reason": reason,
        "balance_after": record.balance_after,
    }


def admin_update_usage_limit(
    db: Session,
    *,
    user_id: str,
    daily_chat_seconds: int | None,
    daily_chat_count: int | None,
    closing_script: str | None,
    actor: str,
) -> dict[str, Any]:
    limit = db.get(UsageLimit, user_id)
    if limit is None:
        limit = UsageLimit(user_id=user_id)
        db.add(limit)
    limit.daily_chat_seconds = daily_chat_seconds
    limit.daily_chat_count = daily_chat_count
    limit.closing_script = closing_script
    record_audit(
        db,
        entity_type="usage_limit",
        entity_id=user_id,
        action="update",
        actor=actor,
        after={
            "daily_chat_seconds": daily_chat_seconds,
            "daily_chat_count": daily_chat_count,
        },
    )
    db.commit()
    return {
        "user_id": user_id,
        "daily_chat_seconds": daily_chat_seconds,
        "daily_chat_count": daily_chat_count,
    }


def admin_create_wake_attempt(
    db: Session, *, user_id: str, outcome: str, actor: str
) -> dict[str, Any]:
    attempt = WakeAttempt(user_id=user_id, outcome=outcome, context="unknown", created_by=actor)
    db.add(attempt)
    db.flush()
    record_audit(
        db,
        entity_type="wake_attempt",
        entity_id=attempt.id,
        action="create",
        actor=actor,
        after={"outcome": outcome},
    )
    db.commit()
    db.refresh(attempt)
    return {"id": attempt.id, "outcome": outcome}
