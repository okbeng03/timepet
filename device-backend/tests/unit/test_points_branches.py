"""积分服务分支补口（T140）：不存在用户、无规则、非延期补足、无升级。"""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.seed import default_definition
from app.models.base import utcnow
from app.models.task import STATUS_PENDING, Task
from app.models.ui import ORIGIN_ADMIN, UiSchema
from app.services.points import (
    adjust_points,
    current_balance,
    earned_for_task,
    get_points_summary,
    last_reason_for_task,
    points_for_duration,
    sync_user_level,
)
from app.services.ui_schema import derive
from app.services.users import create_user


def test_summary_missing_user_raises(db_session: Session) -> None:
    with pytest.raises(NotFoundError):
        get_points_summary(db_session, user_id="missing-user")


def test_default_rule_with_db_when_no_rule_configured(db_session: Session) -> None:
    assert points_for_duration(12, db=db_session) == 12


def test_non_extended_task_makeup_is_zero(db_session: Session) -> None:
    user = create_user(db_session, name="小满", wake_word="满满满")
    task = Task(
        user_id=user.id,
        name="写作业",
        duration_minutes=10,
        start_at=utcnow(),
        points_value=10,
        status=STATUS_PENDING,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    assert earned_for_task(db_session, task.id) == 0
    assert last_reason_for_task(db_session, task.id) is None
    assert current_balance(db_session, user.id) == 0


def test_negative_adjust_clamps_to_zero_and_no_upgrade(db_session: Session) -> None:
    user = create_user(db_session, name="小星", wake_word="星星星")
    adjust_points(db_session, user_id=user.id, delta=-5)
    assert current_balance(db_session, user.id) == 0
    assert sync_user_level(db_session, user) is None


def test_upgrade_uses_db_schema_version_chain(db_session: Session) -> None:
    derive.reset_registry()
    user = create_user(db_session, name="小满", wake_word="满满满")
    db_session.add_all(
        [
            UiSchema(
                version=1,
                name="v1",
                definition=default_definition(),
                origin=ORIGIN_ADMIN,
                active=False,
            ),
            UiSchema(
                version=2,
                name="v2",
                definition=default_definition(),
                origin=ORIGIN_ADMIN,
                active=True,
            ),
        ]
    )
    user.points_total = 150
    db_session.commit()

    info = sync_user_level(db_session, user)

    assert info is not None
    assert info.schema_version == 3
    assert info.pet_component == "pet-l3"
    derived = derive.active_schema()
    assert derived.version == 3
    assert derived.parent_version == 2
    active = db_session.scalar(select(UiSchema).where(UiSchema.active.is_(True)))
    assert active is not None and active.version == 3
