"""积分发放（FR-014）：满分、参与分、补足；设备端只增不减。"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.models.base import utc_naive_to_local, utcnow
from app.models.points import (
    REASON_ADMIN_ADJUST,
    REASON_TASK_EARLY_COMPLETE,
    REASON_TASK_FULL,
    REASON_TASK_MAKEUP,
    REASON_TASK_PARTICIPANT,
    PointsRecord,
    PointsRule,
)
from app.models.task import STATUS_EXTENDED, Task
from app.models.ui import ORIGIN_DEVICE_UPGRADE, UiSchema
from app.models.user import User
from app.services.level import level_for_points, pet_component_for_level, user_key_for
from app.services.sync_hooks import enqueue_upgrade_schema, enqueue_user_points
from app.services.ui_schema.derive import (
    BASE_DEFINITION,
    DerivedSchema,
    adopt_schema,
    derive_definition,
)

# 默认规则：每分钟 1 分（后台可配，CHK036 无难度维度）
DEFAULT_POINTS_PER_MINUTE = 1
# 参与分 = 满分 × 60% × min(参与时长/计划时长, 1)
PARTICIPATION_RATE = 0.6


@dataclass(frozen=True)
class UpgradeInfo:
    """一次升级的派生结果，供 WS 事件与前端庆祝使用。"""

    user_id: str
    from_level: int
    to_level: int
    pet_component: str
    schema_version: int


def streak_days(db: Session, user_id: str, *, now: datetime | None = None) -> int:
    """连续完成天数（今天或昨天起算）；仅满分/提前完成计入。"""

    today = utc_naive_to_local(now or utcnow()).date()
    dates = {
        utc_naive_to_local(record.created_at).date()
        for record in db.execute(
            select(PointsRecord).where(
                PointsRecord.user_id == user_id,
                PointsRecord.reason.in_((REASON_TASK_FULL, REASON_TASK_EARLY_COMPLETE)),
                PointsRecord.delta > 0,
            )
        ).scalars()
    }
    cursor = today if today in dates else today - timedelta(days=1)
    streak = 0
    while cursor in dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def points_for_duration(
    duration_minutes: int,
    *,
    db: Session | None = None,
    user_id: str | None = None,
    now: datetime | None = None,
) -> int:
    """时长→分值映射；后台规则优先，连续完成满足时追加奖励。"""

    # TODO:: 1. 时长必须与规则精确匹配，否则取最接近的规则；
    # 2. 连续完成奖励是固定值，不会根据连续而增长；
    # 3. 连续的分支规则跟时长在一起是否合理？

    minutes = max(0, duration_minutes)
    if db is None:
        return minutes * DEFAULT_POINTS_PER_MINUTE
    rule = db.execute(
        select(PointsRule).where(PointsRule.duration_minutes == minutes).limit(1)
    ).scalar_one_or_none()
    if rule is None:
        return minutes * DEFAULT_POINTS_PER_MINUTE
    bonus = rule.streak_bonus if user_id and streak_days(db, user_id, now=now) >= 2 else 0
    return max(0, rule.points) + max(0, bonus)


def _derive_upgrade_schema(db: Session, *, user_key: str, level: int) -> DerivedSchema:
    active = db.execute(
        select(UiSchema).where(UiSchema.active.is_(True)).limit(1)
    ).scalar_one_or_none()
    base_definition = active.definition if active is not None else BASE_DEFINITION
    parent_version = int(active.version) if active is not None else None
    max_version = int(
        db.scalar(select(func.coalesce(func.max(UiSchema.version), 0))) or 0
    )
    return adopt_schema(
        DerivedSchema(
            version=max(parent_version or 0, max_version) + 1,
            parent_version=parent_version,
            origin=ORIGIN_DEVICE_UPGRADE,
            active=True,
            definition=derive_definition(base_definition, user_key=user_key, level=level),
            pet_component=pet_component_for_level(level),
            user_key=user_key,
        )
    )


def sync_user_level(db: Session, user: User) -> UpgradeInfo | None:
    """按当前积分刷新等级；跨阈值时按数据库版本链派生新 schema。"""

    # TODO:: 等级是希望根据宠物来的；还是说只是积分跟宠物挂钩？

    target = level_for_points(user.points_total)
    if target <= user.level:
        return None
    previous = user.level
    user.level = target
    schema = _derive_upgrade_schema(
        db, user_key=user_key_for(db, user.id), level=target
    )
    for old_schema in db.execute(select(UiSchema)).scalars():
        old_schema.active = False
    existing = db.scalar(select(UiSchema).where(UiSchema.version == schema.version))
    if existing is None:
        db.add(
            UiSchema(
                version=schema.version,
                name=f"level-{target}",
                definition=schema.definition,
                origin=ORIGIN_DEVICE_UPGRADE,
                parent_version=schema.parent_version,
                active=True,
            )
        )
    else:
        existing.name = f"level-{target}"
        existing.definition = schema.definition
        existing.origin = ORIGIN_DEVICE_UPGRADE
        existing.parent_version = schema.parent_version
        existing.active = True
    db.commit()
    enqueue_upgrade_schema(db, user.id, schema)
    return UpgradeInfo(
        user_id=user.id,
        from_level=previous,
        to_level=target,
        pet_component=schema.pet_component,
        schema_version=schema.version,
    )


def earned_for_task(db: Session, task_id: str) -> int:
    total = db.execute(
        select(func.coalesce(func.sum(PointsRecord.delta), 0)).where(
            PointsRecord.task_id == task_id
        )
    ).scalar_one()
    return int(total)


def last_reason_for_task(db: Session, task_id: str) -> str | None:
    """取该任务最近一条积分流水的原因，供 WS 事件与落账保持一致。"""

    record = db.execute(
        select(PointsRecord)
        .where(PointsRecord.task_id == task_id)
        .order_by(PointsRecord.created_at.desc(), PointsRecord.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    return record.reason if record is not None else None


def _apply(
    db: Session,
    user: User,
    *,
    task_id: str | None,
    delta: int,
    reason: str,
) -> PointsRecord:
    if delta == 0:
        delta = 0
    new_total = max(0, user.points_total + delta)
    record = PointsRecord(
        user_id=user.id,
        task_id=task_id,
        delta=delta,
        reason=reason,
        balance_after=new_total,
    )
    user.points_total = new_total
    db.add(record)
    db.commit()
    db.refresh(record)
    enqueue_user_points(db, user.id, new_total)
    return record


def _award_completion(
    db: Session,
    task: Task,
    *,
    reason: str | None,
    now: datetime | None = None,
) -> int:
    user = db.get(User, task.user_id)
    if user is None:
        raise NotFoundError("没有找到这个小朋友")

    already = earned_for_task(db, task.id)
    delta = max(0, task.points_value - already)
    actual_reason = reason or (REASON_TASK_MAKEUP if already > 0 else REASON_TASK_FULL)
    _apply(db, user, task_id=task.id, delta=delta, reason=actual_reason)
    return delta


def award_full(db: Session, task: Task, *, now: datetime | None = None) -> int:
    """确认完成：发放满分（或补足差额）。返回本次增量。"""

    return _award_completion(db, task, reason=None, now=now)


def award_early_complete(db: Session, task: Task, *, now: datetime | None = None) -> int:
    """提前确认完成：满分（或补差）记账并标记为提前完成。"""

    return _award_completion(db, task, reason=REASON_TASK_EARLY_COMPLETE, now=now)


def makeup_extended_ancestors(
    db: Session, task: Task, *, now: datetime | None = None
) -> int:
    """新纪录完成时，沿 parent_task_id 向上补足 extended 祖先的满分差额。"""

    total = 0
    ancestor_id = task.parent_task_id
    seen: set[str] = set()
    while ancestor_id is not None and ancestor_id not in seen:
        seen.add(ancestor_id)
        ancestor = db.get(Task, ancestor_id)
        if ancestor is None:
            break
        if ancestor.status == STATUS_EXTENDED:
            target = points_for_duration(ancestor.duration_minutes)
            already = earned_for_task(db, ancestor.id)
            delta = max(0, target - already)
            if delta > 0:
                user = db.get(User, ancestor.user_id)
                if user is None:
                    raise NotFoundError("没有找到这个小朋友")
                _apply(db, user, task_id=ancestor.id, delta=delta, reason=REASON_TASK_MAKEUP)
                total += delta
        ancestor_id = ancestor.parent_task_id
    return total


def award_participation(
    db: Session,
    task: Task,
    *,
    participated_seconds: float,
    now: datetime | None = None,
) -> int:
    """取消/结束未确认：按参与时长发放参与分。"""

    user = db.get(User, task.user_id)
    if user is None:
        raise NotFoundError("没有找到这个小朋友")

    planned_seconds = max(1, task.duration_minutes * 60)
    ratio = min(1.0, max(0.0, participated_seconds / planned_seconds))
    points = int(round(task.points_value * PARTICIPATION_RATE * ratio))
    if points <= 0:
        return 0
    _apply(db, user, task_id=task.id, delta=points, reason=REASON_TASK_PARTICIPANT)
    return points


def adjust_points(
    db: Session,
    *,
    user_id: str,
    delta: int,
    reason: str = REASON_ADMIN_ADJUST,
) -> PointsRecord:
    """管理员扣分（负 delta）；设备端本地不提供扣分入口。"""

    if delta >= 0:
        raise ValidationError("扣分要用负数哦")
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("没有找到这个小朋友")
    return _apply(db, user, task_id=None, delta=delta, reason=reason)


def get_points_summary(db: Session, *, user_id: str, limit: int = 10) -> dict[str, Any]:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("没有找到这个小朋友")
    sync_user_level(db, user)
    records = list(
        db.execute(
            select(PointsRecord)
            .where(PointsRecord.user_id == user_id)
            .order_by(PointsRecord.created_at.desc())
            .limit(limit)
        ).scalars()
    )
    return {
        "user_id": user_id,
        "points_total": user.points_total,
        "level": user.level,
        "recent_records": [
            {
                "id": record.id,
                "delta": record.delta,
                "reason": record.reason,
                "balance_after": record.balance_after,
                "created_at": record.created_at.isoformat(),
            }
            for record in records
        ],
    }


def current_balance(db: Session, user_id: str) -> int:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("没有找到这个小朋友")
    return user.points_total


def utcnow_or(now: datetime | None) -> datetime:
    return now or utcnow()
