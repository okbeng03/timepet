"""旧数据接口兼容层：全部转发到共享 device 领域表，并标记 Deprecation。"""

from datetime import time
from types import SimpleNamespace
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.admin_data import ManagedWakeConfig
from app.models.db import get_db
from app.security.auth import require_admin
from app.services.versioning import bump_version
from timepet_core.context import actor_scope
from timepet_core.database import utcnow
from timepet_device_domain import ops as domain_ops
from timepet_device_domain.points import PointsRecord
from timepet_device_domain.task import Task
from timepet_device_domain.usage_limit import UsageLimit
from timepet_device_domain.user import User
from timepet_device_domain.wake_attempt import WakeAttempt

router = APIRouter(prefix="/data", tags=["data"])

OUTCOME_BY_KIND = {
    "intent": "success",
    "miss": "no_match",
    "misfire": "false_accept",
    "ambiguous": "ambiguous",
}
KIND_BY_OUTCOME = {value: key for key, value in OUTCOME_BY_KIND.items()}


class TaskCreate(BaseModel):
    user_id: str
    name: str = Field(min_length=1, max_length=50)
    duration_minutes: int = Field(gt=0, le=180)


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
    kind: str = Field(pattern="^(intent|misfire|miss|ambiguous)$")
    wake_word: str = ""


class WakeConfigUpdate(BaseModel):
    similarity_threshold: float = Field(ge=0.0, le=1.0)
    classification_enabled: bool = False


def _deprecated(response: Response, replacement: str) -> None:
    response.headers["Deprecation"] = "true"
    response.headers["Warning"] = f'299 - "use {replacement} instead"'


def _actor(claims: dict[str, Any]) -> str:
    return f"admin:{claims.get('sub', 'unknown')}"


@router.post("/tasks")
def create_task(
    request: TaskCreate,
    response: Response,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/tasks")
    actor = _actor(claims)
    with actor_scope(actor):
        return ok(
            domain_ops.admin_create_task(
                db,
                user_id=request.user_id,
                name=request.name,
                duration_minutes=request.duration_minutes,
                start_at=utcnow(),
                reason="旧接口创建任务",
                actor=actor,
            )
        )


@router.get("/tasks")
def list_tasks(
    user_id: str,
    response: Response,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/tasks")
    items = list(
        db.execute(
            select(Task).where(Task.user_id == user_id, Task.deleted_at.is_(None))
        ).scalars()
    )
    return ok([{"id": item.id, "name": item.name, "status": item.status} for item in items])


@router.post("/alarms")
def create_alarm(
    request: AlarmCreate,
    response: Response,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/alarms")
    actor = _actor(claims)
    value = request.time_str.replace(":", "")
    trigger = time(int(value[:2]), int(value[2:]))
    with actor_scope(actor):
        return ok(
            domain_ops.admin_create_alarm(
                db, user_id=request.user_id, trigger_time=trigger, actor=actor
            )
        )


@router.post("/points")
def add_points(
    request: PointsCreate,
    response: Response,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/points")
    actor = _actor(claims)
    with actor_scope(actor):
        return ok(
            domain_ops.admin_add_points(
                db, user_id=request.user_id, delta=request.delta, reason=request.reason, actor=actor
            )
        )


@router.post("/points/adjust")
def adjust_points(
    request: PointsCreate,
    response: Response,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/points/records/{id}")
    return add_points(request, response, db, claims)


@router.get("/points")
def list_points(
    user_id: str,
    response: Response,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/points")
    user = db.get(User, user_id)
    records = list(
        db.execute(
            select(PointsRecord)
            .where(PointsRecord.user_id == user_id, PointsRecord.deleted_at.is_(None))
            .order_by(PointsRecord.created_at.desc())
        ).scalars()
    )
    return ok(
        {
            "points_total": int(user.points_total) if user else 0,
            "records": [
                {"id": item.id, "delta": item.delta, "reason": item.reason} for item in records
            ],
        }
    )


@router.put("/usage-limits")
def update_usage_limit(
    request: UsageLimitUpdate,
    response: Response,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/usage-limits")
    actor = _actor(claims)
    with actor_scope(actor):
        result = domain_ops.admin_update_usage_limit(
            db,
            user_id=request.user_id,
            daily_chat_seconds=request.daily_chat_seconds,
            daily_chat_count=request.daily_chat_count,
            closing_script=request.closing_script,
            actor=actor,
        )
        bump_version(db)
    return ok(result)


@router.get("/usage-limits")
def list_usage_limits(
    response: Response,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/usage-limits")
    items = list(db.execute(select(UsageLimit)).scalars())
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
    response: Response,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/wake-attempts")
    actor = _actor(claims)
    with actor_scope(actor):
        result = domain_ops.admin_create_wake_attempt(
            db, user_id=request.user_id, outcome=OUTCOME_BY_KIND[request.kind], actor=actor
        )
    return ok({"id": result["id"], "kind": request.kind})


def _wake_view(item: WakeAttempt) -> SimpleNamespace:
    return SimpleNamespace(
        id=item.id,
        user_id=item.user_id,
        kind=KIND_BY_OUTCOME.get(item.outcome, "intent"),
        wake_word=item.matched_phrase,
        context=item.context,
        similarity=item.similarity,
        nearest_wake_word=item.nearest_wake_word,
        had_command=item.had_command,
        latency_ms=item.latency_ms,
        utterance_text=item.utterance_text,
        occurred_at=item.created_at,
        created_at=item.created_at,
    )


@router.get("/wake-attempts")
def list_wake_attempts(
    user_id: str,
    response: Response,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/ops/wake-attempts")
    items = list(
        db.execute(
            select(WakeAttempt).where(WakeAttempt.user_id == user_id)
        ).scalars()
    )
    return ok(
        [
            {
                "id": item.id,
                "kind": KIND_BY_OUTCOME.get(item.outcome, "intent"),
                "wake_word": item.matched_phrase,
            }
            for item in items
        ]
    )


def _wake_config(db: Session) -> ManagedWakeConfig:
    item = db.get(ManagedWakeConfig, "default")
    if item is None:
        item = ManagedWakeConfig(id="default")
        db.add(item)
        db.commit()
        db.refresh(item)
    return item


@router.get("/wake-config")
def read_wake_config(
    response: Response,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/wake-config")
    item = _wake_config(db)
    return ok(
        {
            "similarity_threshold": item.similarity_threshold,
            "classification_enabled": item.classification_enabled,
        }
    )


@router.put("/wake-config")
def update_wake_config(
    request: WakeConfigUpdate,
    response: Response,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/wake-config")
    item = _wake_config(db)
    item.similarity_threshold = request.similarity_threshold
    item.classification_enabled = request.classification_enabled
    db.commit()
    bump_version(db)
    db.refresh(item)
    return ok(
        {
            "similarity_threshold": item.similarity_threshold,
            "classification_enabled": item.classification_enabled,
        }
    )


def _percentile(values: list[int], ratio: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * ratio)))
    return int(ordered[index])


def _wake_summary(items: list[SimpleNamespace], threshold: float, classify: bool) -> dict[str, Any]:
    wake = [
        item
        for item in items
        if item.context in ("standby", "unknown") and item.kind != "ambiguous"
    ]
    success = [item for item in wake if item.kind == "intent"]
    miss = [item for item in wake if item.kind == "miss"]
    misfire = [item for item in wake if item.kind == "misfire"]
    ambiguous = [item for item in items if item.kind == "ambiguous"]
    excluded = [item for item in items if item.context in ("follow_up", "pending_confirm")]

    def _rate(part: list[SimpleNamespace]) -> float:
        return len(part) / len(wake) if wake else 0.0

    failures = []
    for item in miss:
        classification = None
        if classify:
            if item.similarity >= threshold:
                classification = "suspected_miss"
            elif item.utterance_text and len(item.utterance_text.strip()) >= 2:
                classification = "forgotten_wake_word"
            else:
                classification = "unrelated"
        failures.append(
            {
                "id": item.id,
                "text": item.utterance_text,
                "similarity": round(item.similarity, 3),
                "nearest_wake_word": item.nearest_wake_word,
                "classification": classification,
            }
        )

    ordered = sorted(items, key=lambda item: (item.user_id or "", item.occurred_at))
    consecutive_miss: dict[str, int] = {}
    retries = 0
    for item in ordered:
        uid = item.user_id or ""
        if item.context in ("follow_up", "pending_confirm"):
            continue
        if item.kind == "miss":
            consecutive_miss[uid] = consecutive_miss.get(uid, 0) + 1
        elif item.kind == "intent" and consecutive_miss.get(uid, 0) > 0:
            retries += 1
            consecutive_miss[uid] = 0

    confusion: dict[str, int] = {}
    for item in ambiguous:
        words = sorted(part.strip() for part in item.wake_word.split("、") if part.strip())
        if len(words) >= 2:
            confusion[" / ".join(words[:2])] = confusion.get(" / ".join(words[:2]), 0) + 1

    latencies = [item.latency_ms for item in success if item.latency_ms > 0]
    return {
        "total": len(items),
        "wake_total": len(wake),
        "success": len(success),
        "success_rate": _rate(success),
        "miss_rate": _rate(miss),
        "misfire_rate": _rate(misfire),
        "ambiguous": len(ambiguous),
        "excluded": len(excluded),
        "no_command_rate": (
            sum(1 for item in success if not item.had_command) / len(success) if success else 0.0
        ),
        "retry_successes": retries,
        "retry_rate": retries / len(success) if success else 0.0,
        "asr_empty_rate": (
            sum(1 for item in items if not (item.utterance_text or "").strip()) / len(items)
            if items
            else 0.0
        ),
        "latency_p50_ms": _percentile(latencies, 0.5),
        "latency_p95_ms": _percentile(latencies, 0.95),
        "confusion": confusion,
        "failures": failures,
        "note": "比率仅统计待机期；旧数据未标记上下文，按待机期处理",
    }


@router.get("/wake-attempts/stats")
def wake_attempt_stats(
    response: Response,
    user_id: str | None = None,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    _deprecated(response, "/admin/api/data/wake-attempts/stats")
    stmt = select(WakeAttempt)
    if user_id:
        stmt = stmt.where(WakeAttempt.user_id == user_id)
    items = [_wake_view(item) for item in db.execute(stmt).scalars()]
    config = _wake_config(db)
    overall = _wake_summary(items, config.similarity_threshold, config.classification_enabled)
    grouped: dict[str, list[SimpleNamespace]] = {}
    for item in items:
        grouped.setdefault(item.user_id or "", []).append(item)
    return ok(
        {
            **overall,
            "by_user": [
                {
                    "user_id": uid,
                    **_wake_summary(
                        rows, config.similarity_threshold, config.classification_enabled
                    ),
                }
                for uid, rows in grouped.items()
            ],
        }
    )
