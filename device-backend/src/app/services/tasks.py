"""任务服务：创建/确认起算/取消/改期/延期/补确认 + remark 询问（FR-007/032/033）。"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.models.base import iso_utc, local_day_bounds_utc, utc_naive_to_local, utcnow
from app.models.countdown import Countdown
from app.models.task import (
    EXECUTION_POMODORO,
    EXECUTION_STANDARD,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_ENDED_UNCONFIRMED,
    STATUS_EXTENDED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_RESCHEDULED,
    STATUS_TIME_ENDED,
    Task,
    transition_task,
)
from app.services import countdown as countdown_service
from app.services import pomodoro as pomodoro_service
from app.services.memory import memories_for_prompt
from app.services.points import (
    award_early_complete,
    award_full,
    award_participation,
    makeup_extended_ancestors,
    points_for_duration,
)

DURATION_MIN = 1
DURATION_MAX = 180
NAME_MAX_LENGTH = 50
SPLIT_THRESHOLD_MINUTES = 50
FOCUS_CHUNK_MINUTES = 25

REMARK_QUESTIONS = {
    "cancel": "为什么不想做这个任务呀？",
    "reschedule": "想换个时间呀，为什么现在不开始呢？",
    "extend": "还想多做一会儿呀，是什么原因呢？",
}


def get_task(db: Session, task_id: str) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.deleted_at is not None:
        raise NotFoundError("没有找到这个任务")
    return task


def list_tasks(db: Session, *, user_id: str | None = None) -> list[Task]:
    stmt = select(Task).where(Task.deleted_at.is_(None)).order_by(Task.start_at, Task.created_at)
    if user_id is not None:
        stmt = stmt.where(Task.user_id == user_id)
    return list(db.execute(stmt).scalars())


def create_task(
    db: Session,
    *,
    user_id: str,
    name: str,
    duration_minutes: int,
    start_at: datetime | None = None,
    now: datetime | None = None,
) -> Task:
    """创建任务；立即任务 start_at = 当前时刻（进入提醒确认流程）。"""

    moment = now or utcnow()
    trimmed = name.strip()
    if not 1 <= len(trimmed) <= NAME_MAX_LENGTH:
        raise ValidationError("任务名字要 1 到 50 个字哦")
    if not DURATION_MIN <= duration_minutes <= DURATION_MAX:
        raise ValidationError("任务时长要在 1 到 180 分钟之间哦")

    task = Task(
        user_id=user_id,
        name=trimmed,
        duration_minutes=duration_minutes,
        start_at=start_at or moment,
        points_value=points_for_duration(duration_minutes, db=db, user_id=user_id, now=moment),
        status=STATUS_PENDING,
        execution_mode=EXECUTION_STANDARD,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def confirm_text(task: Task, now: datetime | None = None) -> str:
    moment = now or utcnow()
    if task.start_at is None or task.start_at <= moment:
        return f"好呀，{task.name}，{task.duration_minutes} 分钟，准备好了吗？"
    minutes = round((task.start_at - moment).total_seconds() / 60)
    if minutes <= 0:
        return f"好呀，{task.name}马上开始，准备好了吗？"
    if minutes <= 24 * 60:
        return f"好呀，{minutes} 分钟后{task.name}，到点我会提醒你"
    local = utc_naive_to_local(task.start_at).strftime("%m月%d日 %H:%M")
    return f"好呀，{local}开始{task.name}，到点我会提醒你"


def confirm_start(
    db: Session, task_id: str, *, now: datetime | None = None
) -> Countdown:
    """确认开始：自确认时刻起算倒计时（FR-008）。"""

    moment = now or utcnow()
    task = get_task(db, task_id)
    if task.status == STATUS_PENDING:
        transition_task(task, STATUS_REMINDER_UNCONFIRMED)
    if task.status != STATUS_REMINDER_UNCONFIRMED:
        raise ValidationError("这个任务现在不能开始哦")

    if task.execution_mode == EXECUTION_POMODORO:
        _, countdown = pomodoro_service.start_pomodoro(
            db, user_id=task.user_id, task_id=task.id, now=moment
        )
    else:
        countdown = countdown_service.create_countdown(
            db,
            total_seconds=task.duration_minutes * 60,
            now=moment,
            task_id=task.id,
        )
    transition_task(task, STATUS_IN_PROGRESS)
    db.commit()
    db.refresh(task)
    return countdown


def cancel_task(
    db: Session,
    task_id: str,
    *,
    remark_answer: str | None = None,
    now: datetime | None = None,
) -> tuple[Task, int]:
    """取消任务并结算参与分（US4 AC4）。"""

    moment = now or utcnow()
    task = get_task(db, task_id)
    if task.status not in (STATUS_REMINDER_UNCONFIRMED, STATUS_IN_PROGRESS):
        raise ValidationError("这个任务现在不能取消哦")

    participated = 0
    if task.status == STATUS_IN_PROGRESS:
        countdown = countdown_service.running_for_task(db, task.id)
        if countdown is not None:
            participated = countdown_service.cancel_countdown(db, countdown, now=moment)
        if task.execution_mode == EXECUTION_POMODORO:
            session = pomodoro_service.active_session(db, task.user_id)
            if session is not None and session.task_id == task.id:
                pomodoro_service.stop_pomodoro(db, session_id=session.id, now=moment)

    transition_task(task, STATUS_CANCELLED)
    task.remark = _remark("cancel", remark_answer, moment)
    db.commit()
    db.refresh(task)

    awarded = award_participation(
        db, task, participated_seconds=float(participated), now=moment
    )
    return task, awarded


def complete_task(
    db: Session, task_id: str, *, now: datetime | None = None
) -> tuple[Task, int, int]:
    """确认完成：支持提前完成；返回 (任务, 本次发放, 延期祖先补发)（US4 AC1/AC5）。"""

    moment = now or utcnow()
    task = get_task(db, task_id)
    if task.status not in (
        STATUS_IN_PROGRESS,
        STATUS_TIME_ENDED,
        STATUS_ENDED_UNCONFIRMED,
    ):
        raise ValidationError("现在还不能确认完成哦")

    early = task.status == STATUS_IN_PROGRESS
    if early:
        countdown = countdown_service.running_for_task(db, task.id)
        if countdown is not None:
            countdown_service.finish_countdown(db, countdown)
        if task.execution_mode == EXECUTION_POMODORO:
            session = pomodoro_service.active_session(db, task.user_id)
            if session is not None and session.task_id == task.id:
                pomodoro_service.stop_pomodoro(db, session_id=session.id, now=moment)

    transition_task(task, STATUS_COMPLETED)
    db.commit()
    db.refresh(task)
    if early:
        awarded = award_early_complete(db, task, now=moment)
    else:
        awarded = award_full(db, task, now=moment)
    ancestor_makeup = makeup_extended_ancestors(db, task, now=moment)
    return task, awarded, ancestor_makeup


def finish_task_time(db: Session, task: Task, *, now: datetime | None = None) -> int:
    """倒计时归零：进入 time_ended 并发放参与分（FR-014）。返回本次发放额。"""

    moment = now or utcnow()
    if task.status != STATUS_IN_PROGRESS:
        return 0
    transition_task(task, STATUS_TIME_ENDED)
    db.commit()
    db.refresh(task)
    focused = countdown_service.focused_seconds(db, task.id)
    participated = (
        focused
        if task.execution_mode == EXECUTION_POMODORO
        else task.duration_minutes * 60
    )
    return award_participation(
        db, task, participated_seconds=float(participated), now=moment
    )


def timeout_unconfirmed(
    db: Session, task_id: str, *, now: datetime | None = None
) -> int:
    """完成确认超时：仅标记 ended_unconfirmed；参与分已在 time_ended 结算。"""

    task = get_task(db, task_id)
    if task.status != STATUS_TIME_ENDED:
        return 0

    transition_task(task, STATUS_ENDED_UNCONFIRMED)
    db.commit()
    db.refresh(task)
    return 0


def reschedule_task(
    db: Session,
    task_id: str,
    *,
    new_start_at: datetime,
    remark_answer: str | None = None,
    now: datetime | None = None,
) -> Task:
    """改期：复制新纪录并关联原纪录，原纪录仅更新状态（FR-032）。"""

    moment = now or utcnow()
    task = get_task(db, task_id)
    if task.status != STATUS_REMINDER_UNCONFIRMED:
        raise ValidationError("这个任务现在不能改期哦")

    new_task = Task(
        parent_task_id=task.id,
        user_id=task.user_id,
        name=task.name,
        duration_minutes=task.duration_minutes,
        start_at=new_start_at,
        points_value=task.points_value,
        status=STATUS_PENDING,
        execution_mode=task.execution_mode,
    )
    transition_task(task, STATUS_RESCHEDULED)
    task.remark = _remark("reschedule", remark_answer, moment)
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    return new_task


def extend_task(
    db: Session,
    task_id: str,
    *,
    added_minutes: int,
    remark_answer: str | None = None,
    now: datetime | None = None,
) -> Task:
    """延期：按新增时长复制新纪录，新倒计时只走新增部分（FR-032）。"""

    moment = now or utcnow()
    task = get_task(db, task_id)
    if task.status not in (STATUS_TIME_ENDED, STATUS_ENDED_UNCONFIRMED):
        raise ValidationError("这个任务现在不能延期哦")
    if added_minutes <= 0:
        raise ValidationError("要多加几分钟哦")
    if added_minutes > DURATION_MAX:
        raise ValidationError("延期时长不能超过 180 分钟哦")

    new_task = Task(
        parent_task_id=task.id,
        user_id=task.user_id,
        name=task.name,
        duration_minutes=added_minutes,
        start_at=moment,
        points_value=points_for_duration(added_minutes),
        status=STATUS_PENDING,
        execution_mode=task.execution_mode,
    )
    transition_task(task, STATUS_EXTENDED)
    task.remark = _remark("extend", remark_answer, moment)
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    # 延期表示继续做新增的这段时间，无需再等待确认，直接开始倒计时。
    confirm_start(db, new_task.id, now=moment)
    db.refresh(new_task)
    return new_task


def today_pending_count(db: Session, user_id: str, *, now: datetime | None = None) -> int:
    """今日待办：start_at 为当日且状态 ∈ {pending, reminder_unconfirmed, in_progress}。"""

    moment = now or utcnow()
    day_start, day_end = local_day_bounds_utc(moment)
    stmt = select(Task).where(
        Task.user_id == user_id,
        Task.deleted_at.is_(None),
        Task.start_at >= day_start,
        Task.start_at < day_end,
        Task.status.in_(
            [STATUS_PENDING, STATUS_REMINDER_UNCONFIRMED, STATUS_IN_PROGRESS]
        ),
    )
    return len(list(db.execute(stmt).scalars()))


def current_countdown_payload(
    db: Session, user_id: str, *, now: datetime | None = None
) -> dict[str, Any] | None:
    countdown = countdown_service.running_for_user(db, user_id)
    if countdown is None:
        return None
    payload = countdown_service.to_payload(countdown, now=now)
    payload["ends_at"] = iso_utc(countdown.ends_at)
    return payload


def _remark(action: str, answer: str | None, moment: datetime) -> dict[str, Any]:
    return {
        "action": action,
        "question": REMARK_QUESTIONS.get(action, ""),
        "answer": (answer or "").strip() or None,
        "created_at": moment.isoformat(),
    }


def record_remark_answer(
    db: Session,
    task_id: str,
    *,
    action: str,
    answer: str,
    user_id: str | None = None,
    now: datetime | None = None,
) -> Task | None:
    """记录语音追问的原因；任务不存在、用户不匹配或 action 不符时忽略。"""

    task = db.get(Task, task_id)
    if task is None or (user_id is not None and task.user_id != user_id):
        return None
    remark = dict(task.remark or {})
    if remark.get("action") != action:
        return None
    remark["answer"] = answer.strip() or None
    remark["answered_at"] = (now or utcnow()).isoformat()
    task.remark = remark
    db.commit()
    db.refresh(task)
    return task


def _local_split_suggestions(task: Task) -> list[dict[str, Any]]:
    suggestions: list[dict[str, Any]] = []
    remaining = task.duration_minutes
    while remaining > 0:
        minutes = min(FOCUS_CHUNK_MINUTES, remaining)
        suggestions.append(
            {"name": f"{task.name} 第{len(suggestions) + 1}段", "minutes": minutes}
        )
        remaining -= minutes
    return suggestions


async def suggest_task_split(db: Session, task: Task) -> list[dict[str, Any]] | None:
    """FR-013：超长任务给出番茄拆分建议；云端失败时回退本地拆分。"""

    if task.duration_minutes <= SPLIT_THRESHOLD_MINUTES:
        return None
    from app.harness.task_split import suggest_split

    suggestions = await suggest_split(
        db,
        user_id=task.user_id,
        task_name=task.name,
        duration_minutes=task.duration_minutes,
        memories=memories_for_prompt(db, task.user_id),
    )
    return suggestions or _local_split_suggestions(task)


def apply_task_split(db: Session, task: Task, suggestions: list[dict[str, Any]]) -> Task:
    """仅在用户确认后调用：任务切换为番茄执行并保存拆分建议。"""

    plan = []
    for item in suggestions:
        minutes = int(item.get("minutes") or 0)
        if not DURATION_MIN <= minutes <= DURATION_MAX:
            continue
        plan.append(
            {
                "name": str(item.get("name") or task.name)[:NAME_MAX_LENGTH],
                "minutes": minutes,
            }
        )
    if plan:
        task.execution_mode = EXECUTION_POMODORO
        task.remark = {"action": "split", "confirmed": True, "suggestions": plan}
        db.commit()
        db.refresh(task)
    return task

