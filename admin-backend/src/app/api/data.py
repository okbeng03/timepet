"""数据管理端点（T119）：任务/闹钟/积分/限额/扣分/误唤醒统计。"""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.admin_data import (
    ManagedAlarm,
    ManagedPointsRecord,
    ManagedTask,
    ManagedUsageLimit,
    ManagedWakeAttempt,
)
from app.models.db import get_db
from app.security.auth import require_admin
from app.services.versioning import bump_version

router = APIRouter(prefix="/data", tags=["data"])


class TaskCreate(BaseModel):
    user_id: str
    name: str = Field(min_length=1, max_length=128)
    duration_minutes: int = Field(gt=0, le=1440)


class AlarmCreate(BaseModel):
    user_id: str
    time_str: str = Field(min_length=4, max_length=8)
    enabled: bool = True


class PointsCreate(BaseModel):
    user_id: str
    delta: int
    reason: str = "admin"


class UsageLimitUpdate(BaseModel):
    user_id: str
    daily_chat_seconds: int | None = None
    daily_chat_count: int | None = None
    closing_script: str | None = None


class WakeAttemptCreate(BaseModel):
    user_id: str
    kind: str = Field(pattern="^(intent|misfire|miss)$")
    wake_word: str = ""


def _balance(db: Session, user_id: str) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(ManagedPointsRecord.delta), 0)).where(
            ManagedPointsRecord.user_id == user_id
        )
    )
    return int(total or 0)


def _append_points(db: Session, request: PointsCreate) -> dict[str, Any]:
    balance = _balance(db, request.user_id) + request.delta
    record = ManagedPointsRecord(
        user_id=request.user_id,
        delta=request.delta,
        reason=request.reason,
        balance_after=balance,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "user_id": record.user_id,
        "delta": record.delta,
        "reason": record.reason,
        "balance_after": record.balance_after,
    }


@router.post("/tasks")
def create_task(
    request: TaskCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    task = ManagedTask(
        user_id=request.user_id, name=request.name, duration_minutes=request.duration_minutes
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return ok({"id": task.id, "name": task.name, "duration_minutes": task.duration_minutes})


@router.get("/tasks")
def list_tasks(
    user_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    items = list(
        db.execute(select(ManagedTask).where(ManagedTask.user_id == user_id)).scalars()
    )
    return ok([{"id": item.id, "name": item.name, "status": item.status} for item in items])


@router.post("/alarms")
def create_alarm(
    request: AlarmCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    alarm = ManagedAlarm(
        user_id=request.user_id, time_str=request.time_str, enabled=request.enabled
    )
    db.add(alarm)
    db.commit()
    db.refresh(alarm)
    return ok({"id": alarm.id, "time_str": alarm.time_str, "enabled": alarm.enabled})


@router.post("/points")
def add_points(
    request: PointsCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    return ok(_append_points(db, request))


@router.post("/points/adjust")
def adjust_points(
    request: PointsCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    request = request.model_copy(update={"reason": "admin_adjust"})
    return ok(_append_points(db, request))


@router.get("/points")
def list_points(
    user_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    records = list(
        db.execute(
            select(ManagedPointsRecord)
            .where(ManagedPointsRecord.user_id == user_id)
            .order_by(ManagedPointsRecord.created_at.desc())
        ).scalars()
    )
    return ok(
        {
            "points_total": _balance(db, user_id),
            "records": [
                {"id": item.id, "delta": item.delta, "reason": item.reason}
                for item in records
            ],
        }
    )


@router.put("/usage-limits")
def update_usage_limit(
    request: UsageLimitUpdate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    limit = db.get(ManagedUsageLimit, request.user_id)
    if limit is None:
        limit = ManagedUsageLimit(user_id=request.user_id)
        db.add(limit)
    limit.daily_chat_seconds = request.daily_chat_seconds
    limit.daily_chat_count = request.daily_chat_count
    limit.closing_script = request.closing_script
    db.commit()
    bump_version(db)
    return ok(
        {
            "user_id": limit.user_id,
            "daily_chat_seconds": limit.daily_chat_seconds,
            "daily_chat_count": limit.daily_chat_count,
        }
    )


@router.get("/usage-limits")
def list_usage_limits(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(ManagedUsageLimit)).scalars())
    return ok(
        [
            {
                "user_id": item.user_id,
                "daily_chat_seconds": item.daily_chat_seconds,
                "daily_chat_count": item.daily_chat_count,
            }
            for item in items
        ]
    )


@router.post("/wake-attempts")
def create_wake_attempt(
    request: WakeAttemptCreate,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    attempt = ManagedWakeAttempt(
        user_id=request.user_id, kind=request.kind, wake_word=request.wake_word
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return ok({"id": attempt.id, "kind": attempt.kind})


@router.get("/wake-attempts")
def list_wake_attempts(
    user_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    items = list(
        db.execute(
            select(ManagedWakeAttempt).where(ManagedWakeAttempt.user_id == user_id)
        ).scalars()
    )
    return ok(
        [
            {"id": item.id, "kind": item.kind, "wake_word": item.wake_word}
            for item in items
        ]
    )


@router.get("/wake-attempts/stats")
def wake_attempt_stats(
    user_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    rows = list(
        db.execute(
            select(ManagedWakeAttempt.kind, func.count())
            .where(ManagedWakeAttempt.user_id == user_id)
            .group_by(ManagedWakeAttempt.kind)
        ).all()
    )
    counts = {str(kind): int(count) for kind, count in rows}
    total = sum(counts.values())
    return ok(
        {
            "total": total,
            "misfire_rate": counts.get("misfire", 0) / total if total else 0.0,
            "miss_rate": counts.get("miss", 0) / total if total else 0.0,
        }
    )
