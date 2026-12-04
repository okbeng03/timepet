"""状态摘要：闹钟/待办的 WS 同步源，供 `/api/status-summary` 复用。"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.alarm import Alarm
from app.services import tasks as task_service
from app.services.realtime import publish


def status_summary(db: Session, user_id: str) -> dict[str, Any]:
    has_alarm = (
        db.execute(
            select(Alarm)
            .where(Alarm.user_id == user_id, Alarm.enabled.is_(True))
            .limit(1)
        ).scalar_one_or_none()
        is not None
    )
    return {
        "has_alarm": has_alarm,
        "pending_task_count": task_service.today_pending_count(db, user_id),
    }


async def publish_status(db: Session, user_id: str) -> None:
    """闹钟/任务变更后推送 status 组件所需数据。"""

    await publish("status_summary", status_summary(db, user_id), user_id)
