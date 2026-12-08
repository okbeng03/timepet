"""数据页 ops 接口：直接读取共享库中的 device 领域数据。"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.response import ok
from app.models.db import get_db
from app.security.auth import require_admin
from timepet_core.context import actor_scope
from timepet_core.database import iso_utc, normalize_datetime
from timepet_device_domain import ops as domain_ops
from timepet_device_domain.alarm import Alarm
from timepet_device_domain.points import PointsRecord
from timepet_device_domain.task import Task
from timepet_device_domain.user import User

router = APIRouter(prefix="/data/ops", tags=["data-ops"])

STATUS_LABELS = {
    "pending": "待开始",
    "reminder_unconfirmed": "已提醒未确认",
    "in_progress": "进行中",
    "time_ended": "已到时",
    "ended_unconfirmed": "完成确认超时",
    "completed": "已完成",
    "rescheduled": "已改期",
    "cancelled": "已取消",
    "extended": "已延期",
}

REASON_LABELS = {
    "task_full": "正常完成",
    "task_early_complete": "提前完成",
    "task_participant": "参与分",
    "task_makeup": "延期补差",
    "admin_adjust": "管理员调整",
}


class TaskCreateRequest(BaseModel):
    user_id: str
    name: str = Field(min_length=1, max_length=50)
    duration_minutes: int = Field(gt=0, le=180)
    start_at: datetime
    execution_mode: str = "standard"
    reason: str = "后台创建任务"


class ActionRequest(BaseModel):
    reason: str = "后台操作"


class AlarmUpdateRequest(BaseModel):
    enabled: bool
    reason: str = "后台调整闹钟"


class PointsAdjustRequest(BaseModel):
    delta: int
    reason: str = "后台修正积分"


def _task_row(task: Task, earned: int, early: bool, delayed: bool) -> dict[str, Any]:
    return {
        "id": task.id,
        "user_id": task.user_id,
        "name": task.name,
        "status": task.status,
        "status_label": STATUS_LABELS.get(task.status, task.status),
        "start_at": iso_utc(task.start_at) if task.start_at else None,
        "duration_minutes": task.duration_minutes,
        "points_value": task.points_value,
        "earned_points": earned,
        "execution_mode": task.execution_mode,
        "parent_task_id": task.parent_task_id,
        "remark": task.remark,
        "is_early": early,
        "is_delayed": delayed,
        "created_at": iso_utc(task.created_at),
        "updated_at": iso_utc(task.updated_at),
        "modified_by": task.modified_by,
        "row_version": task.row_version,
    }


def _rate(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0.0


@router.get("/users")
def list_domain_users(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    users = list(
        db.execute(
            select(User).where(User.deleted_at.is_(None)).order_by(User.created_at)
        ).scalars()
    )
    return ok(
        [
            {
                "id": user.id,
                "name": user.name,
                "points_total": user.points_total,
                "level": user.level,
                "active": bool(getattr(user, "active", True)),
            }
            for user in users
        ]
    )


@router.get("/tasks")
def list_domain_tasks(
    user_id: str = Query(...),
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    tasks = list(
        db.execute(
            select(Task)
            .where(Task.user_id == user_id, Task.deleted_at.is_(None))
            .order_by(Task.start_at.desc(), Task.created_at.desc())
        ).scalars()
    )
    ids = [task.id for task in tasks]
    earned_by_task: dict[str, int] = {}
    early_tasks: set[str] = set()
    delayed_tasks: set[str] = set()
    if ids:
        for task_id, total in db.execute(
            select(PointsRecord.task_id, func.coalesce(func.sum(PointsRecord.delta), 0))
            .where(PointsRecord.task_id.in_(ids))
            .group_by(PointsRecord.task_id)
        ).all():
            earned_by_task[str(task_id)] = int(total)
        for row in db.execute(
            select(PointsRecord.task_id).where(
                PointsRecord.task_id.in_(ids),
                PointsRecord.reason == "task_early_complete",
            )
        ).all():
            early_tasks.add(str(row[0]))
        for row in db.execute(
            select(Task.parent_task_id).where(Task.parent_task_id.in_(ids))
        ).all():
            delayed_tasks.add(str(row[0]))
        for row in db.execute(
            select(PointsRecord.task_id).where(
                PointsRecord.task_id.in_(ids),
                PointsRecord.reason == "task_makeup",
            )
        ).all():
            delayed_tasks.add(str(row[0]))

    return ok(
        [
            _task_row(
                task,
                earned_by_task.get(task.id, 0),
                task.id in early_tasks,
                task.status == "extended" or task.id in delayed_tasks,
            )
            for task in tasks
        ]
    )


@router.get("/alarms")
def list_domain_alarms(
    user_id: str = Query(...),
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    alarms = list(
        db.execute(
            select(Alarm)
            .where(Alarm.user_id == user_id, Alarm.deleted_at.is_(None))
            .order_by(Alarm.trigger_time, Alarm.created_at)
        ).scalars()
    )
    return ok(
        [
            {
                "id": alarm.id,
                "trigger_time": alarm.trigger_time.strftime("%H:%M"),
                "repeat_rule": alarm.repeat_rule,
                "enabled": alarm.enabled,
                "next_trigger_at": (
                    iso_utc(alarm.next_trigger_at) if alarm.next_trigger_at else None
                ),
                "created_at": iso_utc(alarm.created_at),
                "updated_at": iso_utc(alarm.updated_at),
                "modified_by": alarm.modified_by,
                "row_version": alarm.row_version,
            }
            for alarm in alarms
        ]
    )


@router.get("/points")
def list_domain_points(
    user_id: str = Query(...),
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    user = db.get(User, user_id)
    records = list(
        db.execute(
            select(PointsRecord)
            .where(PointsRecord.user_id == user_id, PointsRecord.deleted_at.is_(None))
            .order_by(PointsRecord.created_at.desc(), PointsRecord.id.desc())
        ).scalars()
    )
    task_ids = {record.task_id for record in records if record.task_id}
    task_names: dict[str, str] = {}
    if task_ids:
        for task_id, name in db.execute(
            select(Task.id, Task.name).where(Task.id.in_(task_ids))
        ).all():
            task_names[str(task_id)] = str(name)

    grouped: dict[str, dict[str, Any]] = {}
    detailed: list[dict[str, Any]] = []
    for record in records:
        task_key = record.task_id or "manual"
        group = grouped.setdefault(
            task_key,
            {
                "task_id": record.task_id,
                "task_name": task_names.get(record.task_id or "", "手动调整"),
                "total_delta": 0,
                "record_count": 0,
                "reasons": {},
                "last_at": None,
            },
        )
        group["total_delta"] += record.delta
        group["record_count"] += 1
        reason = REASON_LABELS.get(record.reason, record.reason)
        group["reasons"][reason] = group["reasons"].get(reason, 0) + record.delta
        created = iso_utc(record.created_at)
        if group["last_at"] is None or created > group["last_at"]:
            group["last_at"] = created
        detailed.append(
            {
                "id": record.id,
                "task_id": record.task_id,
                "task_name": task_names.get(record.task_id or "", "手动调整"),
                "delta": record.delta,
                "reason": record.reason,
                "reason_label": reason,
                "balance_after": record.balance_after,
                "created_at": created,
                "modified_by": record.modified_by,
            }
        )

    return ok(
        {
            "points_total": int(user.points_total) if user else 0,
            "level": int(user.level) if user else 1,
            "groups": sorted(
                grouped.values(), key=lambda item: str(item["last_at"]), reverse=True
            ),
            "records": detailed,
        }
    )


@router.get("/task-stats")
def task_stats(
    user_id: str = Query(...),
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    tasks = list(
        db.execute(
            select(Task).where(Task.user_id == user_id, Task.deleted_at.is_(None))
        ).scalars()
    )
    total = len(tasks)
    counts = {key: 0 for key in STATUS_LABELS}
    for task in tasks:
        counts[task.status] = counts.get(task.status, 0) + 1

    ids = [task.id for task in tasks]
    early_ids: set[str] = set()
    if ids:
        for row in db.execute(
            select(PointsRecord.task_id).where(
                PointsRecord.task_id.in_(ids),
                PointsRecord.reason == "task_early_complete",
            )
        ).all():
            early_ids.add(str(row[0]))

    buckets = [
        (0, 15, "≤15 分钟"),
        (16, 30, "16–30 分钟"),
        (31, 45, "31–45 分钟"),
        (46, 60, "46–60 分钟"),
        (61, 10_000, ">60 分钟"),
    ]
    advice: list[dict[str, Any]] = []
    for low, high, label in buckets:
        selected = [task for task in tasks if low <= task.duration_minutes <= high]
        if not selected:
            continue
        completed = sum(1 for task in selected if task.status == "completed")
        cancelled = sum(1 for task in selected if task.status == "cancelled")
        extended = sum(1 for task in selected if task.status == "extended")
        early = sum(1 for task in selected if task.id in early_ids)
        advice.append(
            {
                "bucket": label,
                "total": len(selected),
                "completed": completed,
                "cancelled": cancelled,
                "extended": extended,
                "early": early,
                "completion_rate": _rate(completed, len(selected)),
                "cancel_rate": _rate(cancelled, len(selected)),
                "delay_rate": _rate(extended, len(selected)),
                "early_rate": _rate(early, len(selected)),
            }
        )

    return ok(
        {
            "total": total,
            "completed": counts.get("completed", 0),
            "cancelled": counts.get("cancelled", 0),
            "extended": counts.get("extended", 0),
            "unfinished": counts.get("time_ended", 0)
            + counts.get("ended_unconfirmed", 0),
            "early": len(early_ids),
            "completion_rate": _rate(counts.get("completed", 0), total),
            "cancel_rate": _rate(counts.get("cancelled", 0), total),
            "delay_rate": _rate(counts.get("extended", 0), total),
            "early_rate": _rate(len(early_ids), total),
            "by_status": counts,
            "advice": advice,
        }
    )


def _actor(claims: dict[str, Any]) -> str:
    return f"admin:{claims.get('sub', 'unknown')}"


def _guard(call: Any, actor: str) -> Any:
    try:
        with actor_scope(actor):
            return call()
    except ValueError as exc:
        raise AppError(code=4000, msg=str(exc), status_code=400) from exc


@router.post("/tasks")
def create_task(
    request: TaskCreateRequest,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    result = _guard(
        lambda: domain_ops.admin_create_task(
            db,
            user_id=request.user_id,
            name=request.name,
            duration_minutes=request.duration_minutes,
            start_at=normalize_datetime(request.start_at),
            execution_mode=request.execution_mode,
            reason=request.reason,
            actor=actor,
        ),
        actor,
    )
    return ok(result)


@router.post("/tasks/{task_id}/cancel")
def cancel_task(
    task_id: str,
    request: ActionRequest,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    result = _guard(
        lambda: domain_ops.admin_cancel_task(
            db, task_id=task_id, reason=request.reason, actor=actor
        ),
        actor,
    )
    return ok(result)


@router.delete("/tasks/{task_id}")
def delete_task(
    task_id: str,
    reason: str = Query(default="后台删除"),
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    result = _guard(
        lambda: domain_ops.admin_delete_task(
            db, task_id=task_id, reason=reason, actor=actor
        ),
        actor,
    )
    return ok(result)


@router.put("/alarms/{alarm_id}")
def update_alarm(
    alarm_id: str,
    request: AlarmUpdateRequest,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    result = _guard(
        lambda: domain_ops.admin_set_alarm_enabled(
            db,
            alarm_id=alarm_id,
            enabled=request.enabled,
            reason=request.reason,
            actor=actor,
        ),
        actor,
    )
    return ok(result)


@router.delete("/alarms/{alarm_id}")
def delete_alarm(
    alarm_id: str,
    reason: str = Query(default="后台删除"),
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    result = _guard(
        lambda: domain_ops.admin_delete_alarm(
            db, alarm_id=alarm_id, reason=reason, actor=actor
        ),
        actor,
    )
    return ok(result)


@router.put("/points/records/{record_id}")
def adjust_points(
    record_id: str,
    request: PointsAdjustRequest,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = _actor(claims)
    result = _guard(
        lambda: domain_ops.admin_adjust_points(
            db,
            record_id=record_id,
            target_delta=request.delta,
            reason=request.reason,
            actor=actor,
        ),
        actor,
    )
    return ok(result)
