"""数据页 ops 接口：直接读取共享 device 领域表。"""

from datetime import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from timepet_core.database import utcnow
from timepet_device_domain.alarm import Alarm
from timepet_device_domain.points import PointsRecord
from timepet_device_domain.task import Task
from timepet_device_domain.user import User


def _seed_domain(db: Session) -> str:
    user = User(id="u-ops", name="小满", wake_word="满满满", points_total=12, level=1)
    task = Task(
        id="t-ops",
        user_id=user.id,
        name="写作业",
        duration_minutes=30,
        start_at=utcnow(),
        points_value=30,
        status="completed",
    )
    alarm = Alarm(
        id="a-ops",
        user_id=user.id,
        trigger_time=time(7, 30),
        repeat_rule="daily",
        enabled=True,
    )
    record = PointsRecord(
        id="p-ops",
        user_id=user.id,
        task_id=task.id,
        delta=12,
        reason="task_early_complete",
        balance_after=12,
    )
    db.add_all([user, task, alarm, record])
    db.commit()
    return user.id


def test_data_ops_reads_shared_domain_tables(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    user_id = _seed_domain(db_session)

    users = client.get("/admin/api/data/ops/users", headers=admin_headers).json()
    assert any(item["id"] == user_id and item["points_total"] == 12 for item in users["data"])

    tasks = client.get(
        "/admin/api/data/ops/tasks",
        params={"user_id": user_id},
        headers=admin_headers,
    ).json()
    assert tasks["data"][0]["name"] == "写作业"
    assert tasks["data"][0]["earned_points"] == 12
    assert tasks["data"][0]["is_early"] is True

    alarms = client.get(
        "/admin/api/data/ops/alarms",
        params={"user_id": user_id},
        headers=admin_headers,
    ).json()
    assert alarms["data"][0]["trigger_time"] == "07:30"

    points = client.get(
        "/admin/api/data/ops/points",
        params={"user_id": user_id},
        headers=admin_headers,
    ).json()
    assert points["data"]["points_total"] == 12
    assert points["data"]["groups"][0]["task_name"] == "写作业"

    stats = client.get(
        "/admin/api/data/ops/task-stats",
        params={"user_id": user_id},
        headers=admin_headers,
    ).json()
    assert stats["data"]["total"] == 1
    assert stats["data"]["early"] == 1
    assert stats["data"]["completion_rate"] == 1.0


def test_data_ops_write_operations_use_shared_domain(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
) -> None:
    user_id = _seed_domain(db_session)
    task = db_session.get(Task, "t-ops")
    assert task is not None
    task.status = "in_progress"
    db_session.commit()

    cancelled = client.post(
        "/admin/api/data/ops/tasks/t-ops/cancel",
        json={"reason": "孩子求助取消"},
        headers=admin_headers,
    ).json()
    assert cancelled["data"]["status"] == "cancelled"
    assert cancelled["data"]["points_awarded"] == 0
    assert db_session.get(Task, "t-ops").modified_by == "admin:parent"  # type: ignore[union-attr]

    alarm = client.put(
        "/admin/api/data/ops/alarms/a-ops",
        json={"enabled": False, "reason": "晚上不需要"},
        headers=admin_headers,
    ).json()
    assert alarm["data"]["enabled"] is False

    adjusted = client.put(
        "/admin/api/data/ops/points/records/p-ops",
        json={"delta": 20, "reason": "核对后修正"},
        headers=admin_headers,
    ).json()
    assert adjusted["data"]["target_delta"] == 20
    assert adjusted["data"]["delta"] == 8
    assert db_session.get(User, user_id).points_total == 20  # type: ignore[union-attr]
