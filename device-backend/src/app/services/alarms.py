"""闹钟服务：重复规则、下次触发、贪睡（FR-006）。"""

from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.models.alarm import (
    REPEAT_ONCE,
    REPEAT_RULES,
    REPEAT_WEEKDAY,
    REPEAT_WEEKEND,
    Alarm,
)
from app.models.base import local_to_utc_naive, utc_naive_to_local, utcnow

MAX_LOOKAHEAD_DAYS = 8


def next_trigger(trigger_time: time, repeat_rule: str, after: datetime) -> datetime | None:
    """按重复规则计算 `after` 之后（含当刻）的下一次触发。"""

    for offset in range(MAX_LOOKAHEAD_DAYS):
        day = after.date() + timedelta(days=offset)
        candidate = datetime.combine(day, trigger_time)
        if candidate < after:
            continue
        if repeat_rule == REPEAT_WEEKDAY and candidate.weekday() >= 5:
            continue
        if repeat_rule == REPEAT_WEEKEND and candidate.weekday() < 5:
            continue
        return candidate
    return None


def next_trigger_utc(
    trigger_time: time, repeat_rule: str, after: datetime
) -> datetime | None:
    """按本地墙钟找下一次触发，再转换成 naive UTC 时间点入库。"""

    local_after = utc_naive_to_local(after)
    local_candidate = next_trigger(trigger_time, repeat_rule, local_after)
    if local_candidate is None:
        return None
    return local_to_utc_naive(local_candidate)


def create_alarm(
    db: Session,
    *,
    user_id: str,
    trigger_time: time,
    repeat_rule: str,
    now: datetime | None = None,
) -> Alarm:
    if repeat_rule not in REPEAT_RULES:
        raise ValidationError("这个重复方式我还不会哦")

    duplicate = db.execute(
        select(Alarm.id).where(
            Alarm.user_id == user_id,
            Alarm.trigger_time == trigger_time,
            Alarm.repeat_rule == repeat_rule,
            Alarm.enabled.is_(True),
        )
    ).first()
    if duplicate is not None:
        raise ValidationError("这个闹钟已经设过啦")

    moment = now or utcnow()
    alarm = Alarm(
        user_id=user_id,
        trigger_time=trigger_time,
        repeat_rule=repeat_rule,
        enabled=True,
        next_trigger_at=next_trigger_utc(trigger_time, repeat_rule, moment),
    )
    db.add(alarm)
    db.commit()
    db.refresh(alarm)
    return alarm


def get_alarm(db: Session, alarm_id: str) -> Alarm:
    alarm = db.get(Alarm, alarm_id)
    if alarm is None or alarm.deleted_at is not None:
        raise NotFoundError("没有找到这个闹钟")
    return alarm


def list_alarms(db: Session, *, user_id: str | None = None) -> list[Alarm]:
    stmt = select(Alarm).where(Alarm.deleted_at.is_(None)).order_by(
        Alarm.trigger_time, Alarm.created_at
    )
    if user_id is not None:
        stmt = stmt.where(Alarm.user_id == user_id)
    return list(db.execute(stmt).scalars())


def delete_alarm(db: Session, alarm_id: str) -> None:
    alarm = get_alarm(db, alarm_id)
    db.delete(alarm)
    db.commit()


def snooze_alarm(
    db: Session,
    alarm_id: str,
    *,
    minutes: int = 5,
    now: datetime | None = None,
) -> Alarm:
    """「过一会提醒」：延后触发，不改重复规则；单次闹钟到时触发后禁用。"""

    if minutes <= 0:
        raise ValidationError("要多等几分钟哦")
    moment = now or utcnow()
    alarm = get_alarm(db, alarm_id)
    alarm.enabled = True
    alarm.next_trigger_at = moment + timedelta(minutes=minutes)
    db.commit()
    db.refresh(alarm)
    return alarm


def advance_after_fire(alarm: Alarm, *, now: datetime) -> Alarm:
    """触发后推进下次时刻；单次闹钟随即禁用。"""

    if alarm.repeat_rule == REPEAT_ONCE:
        alarm.enabled = False
        alarm.next_trigger_at = None
        return alarm
    alarm.next_trigger_at = next_trigger_utc(
        alarm.trigger_time, alarm.repeat_rule, now + timedelta(seconds=1)
    )
    return alarm
