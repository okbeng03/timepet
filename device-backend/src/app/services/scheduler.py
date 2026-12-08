"""调度器：闹钟/任务提醒/倒计时归零/完成确认超时（FR-025/SC-003）。"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.alarm import Alarm
from app.models.base import iso_utc, utc_naive_to_local, utcnow
from app.models.countdown import PHASE_FOCUS, STATUS_FINISHED, STATUS_RUNNING, Countdown
from app.models.pomodoro import PomodoroSession
from app.models.task import (
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REMINDER_UNCONFIRMED,
    STATUS_TIME_ENDED,
    Task,
    transition_task,
)
from app.models.user import User
from app.services import countdown as countdown_service
from app.services import pomodoro as pomodoro_service
from app.services.alarms import advance_after_fire, next_trigger_utc
from app.services.pet_state import (
    Broadcaster,
    PetStateService,
    default_broadcaster,
    pet_state_service,
)
from app.services.reminder_queue import ReminderQueue
from app.services.runtime_state import runtime_state
from app.services.status import publish_status
from app.services.tasks import finish_task_time, timeout_unconfirmed

PRE_REMIND_SECONDS = 60
REMIND_INTERVAL = timedelta(seconds=60)
COMPLETION_TIMEOUT = timedelta(minutes=5)
DEFAULT_TRANSITION = {"duration": 300, "easing": "ease-in-out"}


@dataclass(frozen=True)
class SchedulerEvent:
    type: str
    payload: dict[str, Any]
    user_id: str | None = None


class Scheduler:
    """每秒 tick；触发时刻以注入时钟为准（测试可用假时钟）。"""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = utcnow,
        broadcast: Broadcaster | None = None,
        voice: PetStateService | None = None,
    ) -> None:
        self._clock = clock
        self._broadcast: Broadcaster = broadcast or default_broadcaster
        self._voice = voice or PetStateService(
            broadcaster=self._broadcast, tts=pet_state_service.tts
        )
        self.reminders = ReminderQueue()

    def now(self) -> datetime:
        moment = self._clock()
        if moment.tzinfo is not None:
            moment = moment.astimezone(UTC).replace(tzinfo=None)
        return moment

    # ---------- 恢复 ----------

    @staticmethod
    def _needs_time_repair(alarm: Alarm, moment: datetime) -> bool:
        next_at = alarm.next_trigger_at
        if next_at is None:
            return True
        if next_at <= moment:
            return False
        # 贪睡只差几分钟，不能按每日触发时间重算。
        if 0 < (next_at - moment).total_seconds() <= 600:
            return False
        return utc_naive_to_local(next_at).time() != alarm.trigger_time

    def restore(self, db: Session) -> int:
        """重启恢复：补齐缺失/旧时区口径的闹钟下次触发时刻（FR-025）。"""

        moment = self.now()
        repaired = 0
        alarms = list(
            db.execute(
                select(Alarm).where(Alarm.enabled.is_(True), Alarm.deleted_at.is_(None))
            ).scalars()
        )
        for alarm in alarms:
            if alarm.next_trigger_at is not None and not self._needs_time_repair(
                alarm, moment
            ):
                continue
            alarm.next_trigger_at = next_trigger_utc(
                alarm.trigger_time, alarm.repeat_rule, moment
            )
            repaired += 1
        if repaired:
            db.commit()
        return repaired

    # ---------- tick ----------

    async def tick(self, db: Session) -> list[SchedulerEvent]:
        moment = self.now()
        events: list[SchedulerEvent] = []
        events.extend(self._fire_alarms(db, moment))
        events.extend(self._remind_tasks(db, moment))
        events.extend(self._finish_countdowns(db, moment))
        events.extend(self._timeout_completions(db, moment))
        events.extend(self._ui_mode(db))
        db.commit()

        for event in events:
            self.reminders.enqueue_event(event.type, event.payload, event.user_id)
        item = self.reminders.next_item()
        if item is not None:
            events.append(
                SchedulerEvent(
                    "voice_text", {"phase": "speaking", "text": item[1]}, item[0]
                )
            )

        for event in events:
            if event.type == "voice_text":
                text = event.payload.get("text")
                phase = event.payload.get("phase")
                await self._voice.broadcast_voice(
                    event.user_id,
                    phase if isinstance(phase, str) else "speaking",
                    text if isinstance(text, str) else None,
                )
            else:
                await self._broadcast(event.type, event.payload, event.user_id)
        for user_id in {event.user_id for event in events if event.user_id is not None}:
            await publish_status(db, user_id)
        return events

    # ---------- 闹钟 ----------

    def _fire_alarms(self, db: Session, moment: datetime) -> list[SchedulerEvent]:
        events: list[SchedulerEvent] = []
        alarms = list(
            db.execute(
                select(Alarm).where(
                    Alarm.enabled.is_(True),
                    Alarm.deleted_at.is_(None),
                    Alarm.next_trigger_at.is_not(None),
                    Alarm.next_trigger_at <= moment,
                )
            ).scalars()
        )
        for alarm in alarms:
            events.append(
                SchedulerEvent(
                    "alarm_fired",
                    {
                        "alarm_id": alarm.id,
                        "label": "闹钟时间到啦",
                        "trigger_time": alarm.trigger_time.strftime("%H:%M"),
                    },
                    alarm.user_id,
                )
            )
            runtime_state.set_ringing_alarm(alarm.user_id, alarm.id)
            advance_after_fire(alarm, now=moment)
        return events

    # ---------- 任务提醒 ----------

    def _remind_tasks(self, db: Session, moment: datetime) -> list[SchedulerEvent]:
        events: list[SchedulerEvent] = []
        deadline = moment + timedelta(seconds=PRE_REMIND_SECONDS)
        tasks = list(
            db.execute(
                select(Task).where(
                    Task.deleted_at.is_(None),
                    Task.status.in_([STATUS_PENDING, STATUS_REMINDER_UNCONFIRMED]),
                    Task.start_at <= deadline,
                )
            ).scalars()
        )
        for task in tasks:
            # 用户正在回答确认/补槽时暂不打扰，避免覆盖追问和确认文案。
            if runtime_state.has_pending_interaction(task.user_id):
                continue
            if task.status == STATUS_PENDING:
                transition_task(task, STATUS_REMINDER_UNCONFIRMED)
                task.last_reminder_at = moment
                events.append(
                    SchedulerEvent(
                        "task_reminder",
                        {
                            "task_id": task.id,
                            "name": task.name,
                            "kind": "pre_start",
                            "start_at": iso_utc(task.start_at),
                        },
                        task.user_id,
                    )
                )
                continue

            if moment < task.start_at:
                continue
            last = task.last_reminder_at
            if last is not None and moment - last < REMIND_INTERVAL:
                continue
            task.last_reminder_at = moment
            events.append(
                SchedulerEvent(
                    "task_reminder",
                    {
                        "task_id": task.id,
                        "name": task.name,
                        "kind": "start_due",
                        "start_at": iso_utc(task.start_at),
                    },
                    task.user_id,
                )
            )
        return events

    # ---------- 倒计时归零 ----------

    def _finish_countdowns(self, db: Session, moment: datetime) -> list[SchedulerEvent]:
        events: list[SchedulerEvent] = []
        countdowns = list(
            db.execute(
                select(Countdown).where(
                    Countdown.status == STATUS_RUNNING,
                    Countdown.ends_at <= moment,
                )
            ).scalars()
        )
        for countdown in countdowns:
            countdown.status = STATUS_FINISHED
            db.flush()

            if countdown.pomodoro_session_id:
                session = db.get(PomodoroSession, countdown.pomodoro_session_id)
                if session is not None:
                    events.extend(self._finish_task_pomodoro(db, session, countdown, moment))
                continue

            if countdown.task_id:
                task = db.get(Task, countdown.task_id)
                awarded = 0
                if task is not None and task.status == STATUS_IN_PROGRESS:
                    awarded = finish_task_time(db, task, now=moment)
                events.append(
                    SchedulerEvent(
                        "countdown",
                        {
                            "countdown_id": countdown.id,
                            "task_id": countdown.task_id,
                            "remaining_seconds": 0,
                            "status": STATUS_FINISHED,
                        },
                        task.user_id if task is not None else None,
                    )
                )
                if task is not None:
                    if awarded > 0:
                        events.append(
                            SchedulerEvent(
                                "points",
                                {
                                    "delta": awarded,
                                    "reason": "task_participant",
                                    "task_id": task.id,
                                },
                                task.user_id,
                            )
                        )
                    events.append(
                        SchedulerEvent(
                            "voice_text",
                            {
                                "phase": "speaking",
                                "text": f"时间到啦，{task.name}完成了吗？",
                            },
                            task.user_id,
                        )
                    )
        return events

    def _finish_task_pomodoro(
        self, db: Session, session: PomodoroSession, countdown: Countdown, moment: datetime
    ) -> list[SchedulerEvent]:
        task = db.get(Task, session.task_id) if session.task_id else None
        if (
            task is not None
            and countdown.phase == PHASE_FOCUS
            and task.status == STATUS_IN_PROGRESS
        ):
            focused = countdown_service.focused_seconds(db, task.id)
            if focused >= task.duration_minutes * 60:
                awarded = finish_task_time(db, task, now=moment)
                pomodoro_service.stop_pomodoro(db, session_id=session.id, now=moment)
                db.refresh(session)
                events = [
                    SchedulerEvent(
                        "countdown",
                        countdown_service.to_payload(countdown, now=moment),
                        task.user_id,
                    ),
                    SchedulerEvent(
                        "pomodoro",
                        pomodoro_service.pomodoro_payload(session, countdown, now=moment),
                        task.user_id,
                    ),
                ]
                if awarded > 0:
                    events.append(
                        SchedulerEvent(
                            "points",
                            {"delta": awarded, "reason": "task_participant", "task_id": task.id},
                            task.user_id,
                        )
                    )
                events.append(
                    SchedulerEvent(
                        "voice_text",
                        {"phase": "speaking", "text": f"时间到啦，{task.name}完成了吗？"},
                        task.user_id,
                    )
                )
                return events
        return self._advance_pomodoro(db, session, moment)

    def _advance_pomodoro(
        self, db: Session, session: PomodoroSession, moment: datetime
    ) -> list[SchedulerEvent]:
        session, countdown = pomodoro_service.advance_pomodoro(
            db, session, now=moment
        )
        payload = countdown_service.to_payload(countdown, now=moment)
        payload["pomodoro_session_id"] = session.id
        events = [
            SchedulerEvent("countdown", payload, session.user_id),
            SchedulerEvent(
                "pomodoro",
                pomodoro_service.pomodoro_payload(session, countdown, now=moment),
                session.user_id,
            ),
        ]
        # 所有番茄钟的专注/休息切换都要语音提示，任务关联场景也要播报。
        text = "休息一下，动一动吧" if countdown.phase == "break" else "休息好啦，继续专注吧"
        events.append(
            SchedulerEvent(
                "voice_text",
                {"phase": "speaking", "text": text},
                session.user_id,
            )
        )
        return events

    # ---------- 完成确认超时 ----------

    def _timeout_completions(
        self, db: Session, moment: datetime
    ) -> list[SchedulerEvent]:
        events: list[SchedulerEvent] = []
        tasks = list(
            db.execute(
                select(Task).where(
                    Task.deleted_at.is_(None), Task.status == STATUS_TIME_ENDED
                )
            ).scalars()
        )
        for task in tasks:
            ended_at = db.execute(
                select(Countdown.ends_at)
                .where(
                    Countdown.task_id == task.id,
                    Countdown.status == STATUS_FINISHED,
                )
                .order_by(Countdown.ends_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if ended_at is None or moment - ended_at < COMPLETION_TIMEOUT:
                continue

            timeout_unconfirmed(db, task.id, now=moment)
            events.append(
                SchedulerEvent(
                    "voice_text",
                    {"phase": "speaking", "text": "没关系，我们下次再试试"},
                    task.user_id,
                )
            )
        return events

    # ---------- 界面模式 ----------

    def _ui_mode(self, db: Session) -> list[SchedulerEvent]:
        running = db.execute(
            select(Countdown).where(Countdown.status == STATUS_RUNNING).limit(1)
        ).scalar_one_or_none()
        mode = "focus" if running is not None else "normal"
        previous = runtime_state.mode
        runtime_state.refresh_mode()
        if mode == previous:
            return []

        runtime_state.set_mode(mode)  # type: ignore[arg-type]
        user_count = db.execute(select(User)).scalars().all()
        runtime_state.set_layout_for_users(len(user_count))
        return [
            SchedulerEvent(
                "ui_mode",
                {
                    "mode": mode,
                    "layout": runtime_state.layout,
                    "transition": DEFAULT_TRANSITION,
                },
                None,
            )
        ]
