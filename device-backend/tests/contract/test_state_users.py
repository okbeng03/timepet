"""契约测试：`GET /api/state`、`GET /api/users`（T042）。"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.services.users import create_user, list_users, mask_wake_word


def test_users_endpoint_returns_masked_wake_words(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, name="小美", wake_word="小卡小卡")
    create_user(db_session, name="小刚", wake_word="皮皮鲁")

    response = client.get("/api/users")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert len(body["data"]) == 2
    first = body["data"][0]
    assert first["id"]
    assert first["name"] == "小美"
    assert first["level"] == 1
    assert first["points_total"] == 0
    assert first["wake_word_masked"] == "小＊＊＊"
    assert "小卡小卡" not in first["wake_word_masked"]


def test_state_endpoint_returns_snapshot_for_both_users(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, name="小美", wake_word="小卡小卡")
    create_user(db_session, name="小刚", wake_word="皮皮鲁")

    response = client.get("/api/state")

    assert response.status_code == 200
    body = response.json()
    data = body["data"]
    assert data["active_user_id"] is None
    assert data["ui"] == {"mode": "normal", "layout": "dual"}
    assert len(data["users"]) == 2
    for entry in data["users"]:
        assert entry["pet_state"] == "idle"
        assert entry["countdown"] is None
        assert entry["pomodoro"] is None
        assert entry["usage_limit"] is None
    assert {entry["wake_word"] for entry in data["users"]} == {"小卡小卡", "皮皮鲁"}
    # 校时基准（FR-005）
    assert datetime.fromisoformat(data["server_time"]).tzinfo is not None


def test_state_endpoint_single_layout_for_one_user(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, name="小美", wake_word="小卡小卡")

    data = client.get("/api/state").json()["data"]

    assert data["ui"]["layout"] == "single"
    assert len(data["users"]) == 1


def test_user_limit_is_two(db_session: Session) -> None:
    create_user(db_session, name="小美", wake_word="小卡小卡")
    create_user(db_session, name="小刚", wake_word="皮皮鲁")

    with pytest.raises(ConflictError):
        create_user(db_session, name="小豆", wake_word="豆豆龙")


def test_wake_word_must_be_unique_between_users(db_session: Session) -> None:
    from app.core.errors import ValidationError

    create_user(db_session, name="小美", wake_word="小卡小卡")

    with pytest.raises(ValidationError):
        create_user(db_session, name="小刚", wake_word="小卡小卡")


def test_mask_wake_word_keeps_only_first_char() -> None:
    assert mask_wake_word("小卡") == "小＊"
    assert mask_wake_word("小卡小卡") == "小＊＊＊"


def test_list_users_orders_by_creation(db_session: Session) -> None:
    create_user(db_session, name="小美", wake_word="小卡小卡")
    create_user(db_session, name="小刚", wake_word="皮皮鲁")

    assert [user.name for user in list_users(db_session)] == ["小美", "小刚"]
