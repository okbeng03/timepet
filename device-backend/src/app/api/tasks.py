"""任务 REST 端点与 `GET /api/status-summary`（FR-007/FR-008/FR-032）。"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas import (
    CancelRequest,
    ExtendRequest,
    RescheduleRequest,
    TaskCreateRequest,
    countdown_payload,
    task_payload,
)
from app.core.response import ok
from app.models.base import iso_utc, normalize_datetime
from app.models.countdown import Countdown
from app.models.db import get_db
from app.models.task import EXECUTION_POMODORO, Task
from app.models.user import User
from app.services import countdown as countdown_service
from app.services import pomodoro as pomodoro_service
from app.services import status as status_service
from app.services import tasks as task_service
from app.services.pet_state import pet_state_service
from app.services.points import earned_for_task, last_reason_for_task, sync_user_level
from app.services.realtime import publish, publish_ui_mode
from app.services.runtime_state import runtime_state

router = APIRouter()


async def _publish_countdown_started(
    db: Session, task: Task, countdown: Countdown
) -> None:
    payload = countdown_payload(countdown)
    await publish("countdown", payload, task.user_id)
    runtime_state.set_countdown(task.user_id, payload)
    if countdown.pomodoro_session_id is not None:
        session = pomodoro_service.get_session(db, countdown.pomodoro_session_id)
        if session is not None:
            pomodoro_payload = pomodoro_service.pomodoro_payload(session, countdown)
            await publish("pomodoro", pomodoro_payload, task.user_id)
            runtime_state.set_pomodoro(task.user_id, pomodoro_payload)
    await publish_ui_mode(db)


@router.get("/tasks")
def read_tasks(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ok([task_payload(task) for task in task_service.list_tasks(db, user_id=user_id)])


@router.post("/tasks")
async def create_task(
    payload: TaskCreateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    task = task_service.create_task(
        db,
        user_id=payload.user_id,
        name=payload.name,
        duration_minutes=payload.duration_minutes,
        start_at=(
            normalize_datetime(payload.start_at) if payload.start_at is not None else None
        ),
    )
    text = task_service.confirm_text(task)
    await status_service.publish_status(db, task.user_id)
    return ok({**task_payload(task), "confirm_text": text})


@router.post("/tasks/{task_id}/confirm-start")
async def confirm_start(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    countdown = task_service.confirm_start(db, task_id)
    task = task_service.get_task(db, task_id)
    await _publish_countdown_started(db, task, countdown)
    return ok({"countdown_id": countdown.id, "ends_at": iso_utc(countdown.ends_at)})


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: str, payload: CancelRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    before = task_service.get_task(db, task_id)
    running_countdown = countdown_service.running_for_task(db, task_id)
    pomodoro_session = None
    if before.execution_mode == EXECUTION_POMODORO:
        candidate = pomodoro_service.active_session(db, before.user_id)
        if candidate is not None and candidate.task_id == task_id:
            pomodoro_session = candidate

    task, awarded = task_service.cancel_task(
        db, task_id, remark_answer=payload.remark
    )
    if running_countdown is not None:
        db.refresh(running_countdown)
        countdown_data = countdown_payload(running_countdown)
        countdown_data["remaining_seconds"] = 0
        await publish("countdown", countdown_data, task.user_id)
        runtime_state.set_countdown(task.user_id, None)
    if pomodoro_session is not None:
        await publish(
            "pomodoro_stopped",
            {
                "pomodoro_session_id": pomodoro_session.id,
                "rounds_completed": pomodoro_session.rounds_completed,
            },
            task.user_id,
        )
        runtime_state.set_pomodoro(task.user_id, None)
    await publish_ui_mode(db)
    await _publish_points(db, task.user_id, awarded, "task_participant", task.id)
    await status_service.publish_status(db, task.user_id)
    return ok({"points_awarded": awarded})


@router.post("/tasks/{task_id}/complete")
async def complete_task(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    running_countdown = countdown_service.running_for_task(db, task_id)
    earned_before = earned_for_task(db, task_id)
    task, awarded, ancestor_makeup = task_service.complete_task(db, task_id)
    if running_countdown is not None:
        payload = countdown_payload(running_countdown)
        payload["remaining_seconds"] = 0
        await publish("countdown", payload, task.user_id)
        runtime_state.set_countdown(task.user_id, None)
        await publish_ui_mode(db)
    await _publish_points(
        db,
        task.user_id,
        awarded + ancestor_makeup,
        last_reason_for_task(db, task.id) or "task_full",
        task.id,
    )
    await pet_state_service.transition(
        task.user_id, "happy", {"reason": "task_completed"}
    )
    await status_service.publish_status(db, task.user_id)
    return ok(
        {
            "points_awarded": awarded,
            "is_makeup": ancestor_makeup > 0
            or (earned_before > 0 and awarded < task.points_value),
        }
    )


@router.post("/tasks/{task_id}/reschedule")
async def reschedule_task(
    task_id: str, payload: RescheduleRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    new_task = task_service.reschedule_task(
        db,
        task_id,
        new_start_at=normalize_datetime(payload.new_start_at),
        remark_answer=payload.remark,
    )
    await status_service.publish_status(db, new_task.user_id)
    return ok(task_payload(new_task))


@router.post("/tasks/{task_id}/extend")
async def extend_task(
    task_id: str, payload: ExtendRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    new_task = task_service.extend_task(
        db,
        task_id,
        added_minutes=payload.added_minutes,
        remark_answer=payload.remark,
    )
    countdown = countdown_service.running_for_task(db, new_task.id)
    if countdown is not None:
        await _publish_countdown_started(db, new_task, countdown)
    await status_service.publish_status(db, new_task.user_id)
    return ok(task_payload(new_task))


@router.get("/status-summary")
def status_summary(
    user_id: str = Query(...), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return ok(
        {
            "user_id": user_id,
            **status_service.status_summary(db, user_id),
            "countdown": task_service.current_countdown_payload(db, user_id),
        }
    )


async def _publish_points(
    db: Session, user_id: str, delta: int, reason: str, task_id: str | None
) -> None:
    if delta <= 0:
        return
    user = db.get(User, user_id)
    upgrade = sync_user_level(db, user) if user is not None else None
    payload: dict[str, Any] = {
        "delta": delta,
        "balance_after": user.points_total if user is not None else delta,
        "level": user.level if user is not None else 1,
        "reason": reason,
        "task_id": task_id,
    }
    if upgrade is not None:
        payload.update(
            {
                "leveled_up": True,
                "pet_component": upgrade.pet_component,
                "schema_version": upgrade.schema_version,
            }
        )
    await publish("points", payload, user_id)
    if upgrade is not None:
        await publish(
            "schema_changed",
            {
                "version": upgrade.schema_version,
                "reason": "level_up",
                "pet_component": upgrade.pet_component,
            },
            user_id,
        )
