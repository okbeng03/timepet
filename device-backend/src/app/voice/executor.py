"""语音意图执行分发：把本地 Intent 转成现有 REST 端点调用（FR-005~FR-009）。

复用端点以沿用其 WS 广播与运行时状态更新；端点返回的文案由管线负责 TTS。
"""

import inspect
import random
import re
from datetime import datetime, time, timedelta
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import alarms as alarm_endpoints
from app.api import pomodoro as pomodoro_endpoints
from app.api import tasks as task_endpoints
from app.api.schemas import (
    AlarmCreateRequest,
    CancelRequest,
    ExtendRequest,
    PomodoroStartRequest,
    RescheduleRequest,
    SnoozeRequest,
    TaskCreateRequest,
)
from app.core.errors import ValidationError
from app.harness.pipeline import run_harness
from app.harness.routing import route_unknown
from app.models.alarm import REPEAT_DAILY, REPEAT_ONCE, REPEAT_WEEKDAY, REPEAT_WEEKEND, Alarm
from app.models.base import localnow, utc_aware, utcnow
from app.models.task import (
    STATUS_ENDED_UNCONFIRMED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_TIME_ENDED,
    Task,
)
from app.models.user import User
from app.services import alarms as alarm_service
from app.services import pomodoro as pomodoro_service
from app.services.realtime import publish
from app.services.runtime_state import runtime_state
from app.services.tasks import (
    REMARK_QUESTIONS,
    apply_task_split,
    record_remark_answer,
    suggest_task_split,
)
from app.voice.confirmer import ConfirmationPrompt, action_prompt, confirmer
from app.voice.intent import (
    UNKNOWN_REPLY,
    Intent,
    clock_to_utc,
    extract_remark,
    resolve_datetime_utc,
    time_answer_text,
)

_NO_TASK = "现在没有可以做这个操作的任务哦"
_NO_POMODORO = "现在没有正在进行的番茄钟哦"
_NO_RINGING = "现在没有正在响的闹钟哦"
_NO_ALARM = "没有找到你说的那个闹钟哦"
_AMBIGUOUS_ALARM = "有两个差不多的闹钟，你能说得更清楚一点吗？"
_GREETING_REPLIES = (
    "你好呀，{name}，我在呢！",
    "{name}，你来啦！今天想做什么呀？",
    "嗨，{name}！我一直在这儿等你哦",
    "{name}，见到你真开心！",
)
_TASK_START_WINDOW = timedelta(minutes=1)


def _matching_alarm(db: Session, user_id: str, intent: Intent) -> tuple[Alarm | None, bool]:
    """按说话里的时刻匹配闹钟；返回 (闹钟, 是否有歧义)。"""

    at = intent.slots.get("at")
    alarms = alarm_service.list_alarms(db, user_id=user_id)
    if at is not None:
        clock = time.fromisoformat(str(at))
        alarms = [alarm for alarm in alarms if alarm.trigger_time == clock]
    if not alarms:
        return None, False
    if len(alarms) > 1:
        return None, True
    return alarms[0], False


def _latest_task(
    db: Session,
    user_id: str,
    statuses: tuple[str, ...],
    *,
    start_before: datetime | None = None,
) -> Task | None:
    stmt = select(Task).where(Task.user_id == user_id, Task.status.in_(statuses))
    if start_before is not None:
        stmt = stmt.where(Task.start_at <= start_before)
    stmt = stmt.order_by(Task.start_at.desc()).limit(1)
    return db.execute(stmt).scalar_one_or_none()


async def _call(func: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    result = func(*args, **kwargs)
    if inspect.isawaitable(result):
        result = await result
    return cast(dict[str, Any], result)


def _remark_from(intent: Intent, command: str | None, task: Task) -> str | None:
    return extract_remark(
        command or intent.raw, task_name=task.name
    ) or intent.slots.get("remark") or intent.slots.get("extra")


def _ask_remark(user_id: str, task_id: str, action: str) -> str:
    async def save_answer(db: Any, answer: str) -> str:
        updated = record_remark_answer(
            db, task_id, action=action, answer=answer, user_id=user_id
        )
        return "好，我记下来啦" if updated is not None else "好，先不记啦"

    return confirmer.ask(user_id, REMARK_QUESTIONS[action], save_answer)


async def _start_now(db: Session, task_id: str, task_name: str) -> str:
    await _call(task_endpoints.confirm_start, task_id, db)
    return f"{task_name}开始啦，倒计时已经走起来啦"


async def _maybe_offer_split(
    db: Session, user_id: str, task: Task, *, auto_start: bool = False
) -> str | None:
    suggestions = await suggest_task_split(db, task)
    if not suggestions:
        return None
    task_id = task.id
    task_name = task.name

    async def accept(action_db: Any) -> str:
        current_db = cast(Session, action_db)
        current_task = current_db.get(Task, task_id)
        if current_task is None:
            return "没有找到这个任务哦"
        apply_task_split(current_db, current_task, suggestions)
        if auto_start:
            return (
                f"好，用番茄专注来做，"
                f"{await _start_now(current_db, task_id, task_name)}"
            )
        return "好，那我们用番茄专注来做啦"

    async def cancel(action_db: Any) -> str:
        current_db = cast(Session, action_db)
        return (
            f"好，那先按普通倒计时来，"
            f"{await _start_now(current_db, task_id, task_name)}"
        )

    prompt = ConfirmationPrompt(
        question="这个任务比较长，要不要试试番茄专注呀？",
        cancel_reply="好，那先按普通倒计时来",
        cancel_action=cancel if auto_start else None,
    )
    return confirmer.begin(user_id, prompt, accept)


def _task_name(intent: Intent) -> str:
    """从原始指令里剥掉动词、时间表达与时长，留下任务名。"""

    text = intent.raw
    for marker in (
        "添加任务", "建一个任务", "创建任务", "建任务", "任务", "计划",
        "帮我", "给我", "一个", "提醒我", "开始",
    ):
        text = text.replace(marker, "")
    text = re.sub(
        r"明天|后天|今天|马上|立刻|现在|凌晨|早上|上午|中午|下午|晚上", "", text
    )
    text = re.sub(r"\d{1,2}[点:：]\d{0,2}分?", "", text)
    relative = r"\s*(?:以后|之后|后)"
    text = re.sub(
        rf"(\d+|[一二两三四五六七八九十]+)\s*个?\s*半\s*小时{relative}", "", text
    )
    text = re.sub(rf"(\d+|[一二两三四五六七八九十]+)\s*个?\s*小时{relative}", "", text)
    text = re.sub(rf"(\d+|[一二两三四五六七八九十]+)\s*分(?:钟)?{relative}", "", text)
    text = re.sub(rf"半\s*小时{relative}", "", text)
    text = re.sub(r"(\d+|[一二两三四五六七八九十]+)\s*小时半?", "", text)
    text = re.sub(r"(\d+|[一二两三四五六七八九十]+)\s*分(钟)?", "", text)
    text = re.sub(r"半小时", "", text)
    return text.strip("：:，,。 0123456789").strip("的").strip() or "新任务"


def _repeat_rule(text: str) -> str:
    if "工作日" in text:
        return REPEAT_WEEKDAY
    if "周末" in text:
        return REPEAT_WEEKEND
    if "每天" in text:
        return REPEAT_DAILY
    return REPEAT_ONCE


async def execute_intent(
    db: Session, intent: Intent, user: User, *, command: str = ""
) -> str | None:
    """执行意图并返回需要 TTS 播报的文案；无需额外播报时返回 None。"""

    raw = command or intent.raw
    slots = intent.slots
    name = intent.name

    if name == "greeting":
        return random.choice(_GREETING_REPLIES).format(name=user.name)

    if name == "time_query":
        return time_answer_text(localnow())

    if name == "add_task":
        minutes = slots.get("duration_minutes")
        if minutes is None:
            return "这个任务要做多久呀？比如说三十分钟"
        start_at = None
        start_in = slots.get("start_in_minutes")
        start_now = start_in is not None and int(start_in) == 0
        if start_in is not None:
            start_at = utcnow() + timedelta(minutes=int(start_in))
        else:
            at = slots.get("at")
            if at is not None:
                clock = time.fromisoformat(str(at))
                start_at = clock_to_utc(
                    clock, utcnow(), day_offset=int(slots.get("day_offset", 0))
                )
        result = await _call(
            task_endpoints.create_task,
            TaskCreateRequest(
                user_id=user.id,
                name=_task_name(intent),
                duration_minutes=int(minutes),
                start_at=utc_aware(start_at) if start_at is not None else None,
            ),
            db,
        )
        task_id = str(result["data"]["id"])
        task = db.get(Task, task_id)
        if task is not None:
            split_reply = await _maybe_offer_split(
                db, user.id, task, auto_start=start_now
            )
            if split_reply is not None:
                return split_reply
        if start_now and task is not None:
            return f"好，{await _start_now(db, task.id, task.name)}"
        return str(result["data"].get("confirm_text", "好呀，任务建好啦"))

    if name == "confirm_start":
        task = _latest_task(
            db,
            user.id,
            (STATUS_PENDING, STATUS_REMINDER_UNCONFIRMED),
            start_before=utcnow() + _TASK_START_WINDOW,
        )
        if task is None:
            return "现在没有要开始的任务哦"
        await _call(task_endpoints.confirm_start, task.id, db)
        return "好，倒计时开始啦"

    if name == "cancel_task":
        task = _latest_task(db, user.id, (STATUS_REMINDER_UNCONFIRMED, STATUS_IN_PROGRESS))
        if task is None:
            return _NO_TASK
        remark = _remark_from(intent, command, task)
        await _call(
            task_endpoints.cancel_task, task.id, CancelRequest(remark=remark), db
        )
        if remark:
            return "没关系，下次再一起努力。"
        question = _ask_remark(user.id, task.id, "cancel")
        return f"没关系，下次再一起努力。{question}"

    if name == "complete_task":
        task = _latest_task(
            db,
            user.id,
            (STATUS_IN_PROGRESS, STATUS_TIME_ENDED, STATUS_ENDED_UNCONFIRMED),
        )
        if task is None:
            return _NO_TASK
        result = await _call(task_endpoints.complete_task, task.id, db)
        awarded = result["data"].get("points_awarded", 0)
        return f"太棒啦，任务完成，获得 {awarded} 分！"

    if name == "reschedule_task":
        task = _latest_task(db, user.id, (STATUS_REMINDER_UNCONFIRMED,))
        if task is None:
            return _NO_TASK
        start_in_minutes = slots.get("start_in_minutes")
        new_start_at: datetime | None
        if start_in_minutes is not None:
            new_start_at = utcnow() + timedelta(minutes=int(start_in_minutes))
        else:
            new_start_at = resolve_datetime_utc(raw, utcnow())
        if new_start_at is None:
            return "你想改到什么时候呀？比如说明天早上七点"
        remark = _remark_from(intent, command, task)
        await _call(
            task_endpoints.reschedule_task,
            task.id,
            RescheduleRequest(new_start_at=utc_aware(new_start_at), remark=remark),
            db,
        )
        if remark:
            return "好呀，任务已经改期啦。"
        question = _ask_remark(user.id, task.id, "reschedule")
        return f"好呀，任务已经改期啦。{question}"

    if name == "extend_task":
        task = _latest_task(db, user.id, (STATUS_TIME_ENDED, STATUS_ENDED_UNCONFIRMED))
        if task is None:
            return _NO_TASK
        added = slots.get("duration_minutes")
        if added is None:
            return "想再加几分钟呀？"
        remark = _remark_from(intent, command, task)
        await _call(
            task_endpoints.extend_task,
            task.id,
            ExtendRequest(added_minutes=int(added), remark=remark),
            db,
        )
        if remark:
            return f"好，再延长 {int(added)} 分钟，倒计时开始啦。"
        question = _ask_remark(user.id, task.id, "extend")
        return f"好，再延长 {int(added)} 分钟，倒计时开始啦。{question}"

    if name == "set_alarm":
        at = slots.get("at")
        if at is None:
            return "你想设几点闹钟呀？"
        try:
            await _call(
                alarm_endpoints.create_alarm,
                AlarmCreateRequest(
                    user_id=user.id,
                    trigger_time=time.fromisoformat(str(at)),
                    repeat_rule=_repeat_rule(raw),
                ),
                db,
            )
        except ValidationError as exc:
            return exc.msg
        return "好，闹钟设好啦"

    if name == "stop_alarm":
        alarm_id = runtime_state.get_ringing_alarm(user.id)
        if alarm_id is None:
            return _NO_RINGING
        runtime_state.set_ringing_alarm(user.id, None)
        await publish("alarm_cleared", {"alarm_id": alarm_id}, user.id)
        return "好，闹钟已经关掉啦"

    if name == "snooze_alarm":
        alarm_id = runtime_state.get_ringing_alarm(user.id)
        if alarm_id is None:
            return _NO_RINGING
        minutes = int(slots.get("duration_minutes") or 5)
        await _call(
            alarm_endpoints.snooze_alarm,
            alarm_id,
            SnoozeRequest(minutes=minutes),
            db,
        )
        runtime_state.set_ringing_alarm(user.id, None)
        await publish("alarm_cleared", {"alarm_id": alarm_id}, user.id)
        return f"好，{minutes} 分钟后再提醒你"

    if name == "delete_alarm":
        alarm, ambiguous = _matching_alarm(db, user.id, intent)
        if ambiguous:
            return _AMBIGUOUS_ALARM
        if alarm is None:
            return _NO_ALARM
        label = alarm.trigger_time.strftime("%H:%M")

        async def do_delete() -> str:
            await _call(alarm_endpoints.delete_alarm, alarm.id, db)
            if runtime_state.get_ringing_alarm(user.id) == alarm.id:
                runtime_state.set_ringing_alarm(user.id, None)
                await publish("alarm_cleared", {"alarm_id": alarm.id}, user.id)
            return f"好，{label} 的闹钟已经删掉啦"

        return confirmer.begin(user.id, action_prompt("删除", label), do_delete)

    if name == "start_pomodoro":
        minutes = slots.get("duration_minutes") or 25
        await _call(
            pomodoro_endpoints.start_pomodoro,
            PomodoroStartRequest(user_id=user.id, focus_minutes=int(minutes)),
            db,
        )
        return "好，番茄钟开始啦，专注一点哦"

    if name == "stop_pomodoro":
        session = pomodoro_service.active_session(db, user.id)
        if session is None:
            return _NO_POMODORO
        await _call(pomodoro_endpoints.stop_pomodoro, session.id, db)
        return "好，番茄钟停啦"

    if name == "unknown":
        # FR-041：本地规则未命中转 harness 场景路由，仍受限额/安全过滤/失败提示约束
        harness_result = await run_harness(
            db,
            user_id=user.id,
            session_id=None,
            capability=route_unknown(raw),
            text=raw,
        )
        return harness_result.text

    return UNKNOWN_REPLY
