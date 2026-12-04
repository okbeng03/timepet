"""同步上行钩子（T127）：llm_record/wake/usage/points/upgrade 入队。"""

from sqlalchemy.orm import Session

from app.models.points import REASON_TASK_FULL, PointsRecord
from app.models.user import User
from app.models.wake_attempt import OUTCOME_FALSE_ACCEPT, WakeAttempt
from app.services import llm_log
from app.services.sync_hooks import (
    enqueue_upgrade_schema,
    enqueue_usage_usage,
    enqueue_user_points,
    enqueue_wake_attempt,
)
from app.services.users import create_user


def _types(db: Session) -> set[str]:
    from sqlalchemy import select

    from app.models.sync_queue import SyncQueueItem

    return {
        str(item.entity_type)
        for item in db.execute(select(SyncQueueItem)).scalars()
    }


def test_llm_record_is_enqueued(db_session: Session) -> None:
    llm_log.record(
        db_session,
        user_id="u-1",
        session_id=None,
        capability="chat",
        model="demo",
        response_summary="你好",
    )
    assert "llm_record" in _types(db_session)


def test_wake_usage_points_and_upgrade_hooks(db_session: Session) -> None:
    user: User = create_user(db_session, name="小满", wake_word="满满满")
    attempt = WakeAttempt(
        user_id=user.id, outcome=OUTCOME_FALSE_ACCEPT, matched_phrase="满满满"
    )
    db_session.add(attempt)
    db_session.commit()
    enqueue_wake_attempt(db_session, attempt)

    limit = type("Limit", (), {"user_id": user.id, "used_count_today": 2})()
    enqueue_usage_usage(db_session, limit)  # type: ignore[arg-type]

    record = PointsRecord(
        user_id=user.id, delta=10, reason=REASON_TASK_FULL, balance_after=10
    )
    db_session.add(record)
    db_session.commit()
    enqueue_user_points(db_session, user.id, 10)

    schema = type(
        "Schema", (), {"version": 2, "parent_version": 1, "definition": {}}
    )()
    enqueue_upgrade_schema(db_session, user.id, schema)  # type: ignore[arg-type]

    types = _types(db_session)
    assert {"wake_attempt", "usage_usage", "user_points", "ui_schema"} <= types
