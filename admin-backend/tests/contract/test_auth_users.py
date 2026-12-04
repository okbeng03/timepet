"""管理端鉴权与用户管理契约（T112）。"""

from fastapi.testclient import TestClient


def test_login_and_me(client: TestClient) -> None:
    body = client.post(
        "/admin/api/auth/login",
        json={"username": "parent", "password": "Timepet123"},
    ).json()
    assert body["code"] == 0
    token = body["data"]["access_token"]
    response = client.get(
        "/admin/api/auth/me", headers={"Authorization": f"Bearer {token}"}
    ).json()
    assert response["data"]["username"] == "parent"


def test_users_crud_and_wake_word_similarity(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    created = client.post(
        "/admin/api/users",
        json={"name": "小满", "wake_word": "满满满"},
        headers=admin_headers,
    ).json()
    assert created["code"] == 0
    user_id = created["data"]["id"]

    listed = client.get("/admin/api/users", headers=admin_headers).json()
    assert any(item["id"] == user_id for item in listed["data"])

    similar = client.post(
        "/admin/api/users",
        json={"name": "小星", "wake_word": "满满满"},
        headers=admin_headers,
    ).json()
    assert similar["code"] == 4090
    assert "相近" in similar["msg"]

    updated = client.put(
        f"/admin/api/users/{user_id}",
        json={"name": "小满满分", "wake_word": "小满小满"},
        headers=admin_headers,
    ).json()
    assert updated["data"]["wake_word"] == "小满小满"


def test_active_user_limit_and_delete(client: TestClient, admin_headers: dict[str, str]) -> None:
    for name, wake_word in (("小满", "满满满"), ("小星", "星星星")):
        created = client.post(
            "/admin/api/users",
            json={"name": name, "wake_word": wake_word},
            headers=admin_headers,
        ).json()
        assert created["code"] == 0

    third = client.post(
        "/admin/api/users",
        json={"name": "小月", "wake_word": "月月月"},
        headers=admin_headers,
    ).json()
    assert third["code"] == 4090
    assert "启用" in third["msg"]

    listed = client.get("/admin/api/users", headers=admin_headers).json()["data"]
    target = next(item for item in listed if item["name"] == "小满")
    disabled = client.put(
        f"/admin/api/users/{target['id']}", json={"active": False}, headers=admin_headers
    ).json()
    assert disabled["data"]["active"] is False

    third = client.post(
        "/admin/api/users",
        json={"name": "小月", "wake_word": "月月月"},
        headers=admin_headers,
    ).json()
    assert third["code"] == 0

    reenabled = client.put(
        f"/admin/api/users/{target['id']}", json={"active": True}, headers=admin_headers
    ).json()
    assert reenabled["code"] == 4090

    deleted = client.delete(
        f"/admin/api/users/{third['data']['id']}", headers=admin_headers
    ).json()
    assert deleted["code"] == 0

    reenabled = client.put(
        f"/admin/api/users/{target['id']}", json={"active": True}, headers=admin_headers
    ).json()
    assert reenabled["code"] == 0


def test_unauthorized_without_token(client: TestClient) -> None:
    response = client.get("/admin/api/users")
    assert response.status_code == 401
