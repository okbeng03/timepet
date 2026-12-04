"""闹钟端点（FR-006）。"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas import AlarmCreateRequest, SnoozeRequest, alarm_payload
from app.core.response import ok
from app.models.alarm import Alarm
from app.models.db import get_db
from app.services import alarms as alarm_service
from app.services import status as status_service

router = APIRouter()


@router.get("/alarms")
def read_alarms(
    user_id: str | None = Query(default=None), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return ok(
        [alarm_payload(alarm) for alarm in alarm_service.list_alarms(db, user_id=user_id)]
    )


@router.post("/alarms")
async def create_alarm(
    payload: AlarmCreateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    alarm = alarm_service.create_alarm(
        db,
        user_id=payload.user_id,
        trigger_time=payload.trigger_time,
        repeat_rule=payload.repeat_rule,
    )
    await status_service.publish_status(db, alarm.user_id)
    return ok(alarm_payload(alarm))


@router.delete("/alarms/{alarm_id}")
async def delete_alarm(alarm_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    alarm = db.get(Alarm, alarm_id)
    user_id = alarm.user_id if alarm is not None else None
    alarm_service.delete_alarm(db, alarm_id)
    if user_id is not None:
        await status_service.publish_status(db, user_id)
    return ok({"deleted": True})


@router.post("/alarms/{alarm_id}/snooze")
async def snooze_alarm(
    alarm_id: str, payload: SnoozeRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    alarm = alarm_service.snooze_alarm(db, alarm_id, minutes=payload.minutes)
    await status_service.publish_status(db, alarm.user_id)
    return ok(alarm_payload(alarm))
