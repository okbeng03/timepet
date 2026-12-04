"""Provider/场景路由管理员专属与密钥脱敏（T113/T123）。"""

from fastapi.testclient import TestClient


def test_provider_requires_super_admin(
    client: TestClient,
    admin_headers: dict[str, str],
    super_admin_headers: dict[str, str],
) -> None:
    payload = {
        "kind": "llm",
        "provider": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "api_key": "sk-secret",
    }
    denied = client.post("/admin/api/providers", json=payload, headers=admin_headers)
    assert denied.json()["code"] == 4030

    created = client.post("/admin/api/providers", json=payload, headers=super_admin_headers)
    assert created.json()["code"] == 0
    config_id = created.json()["data"]["id"]

    listed = client.get("/admin/api/providers", headers=super_admin_headers).json()
    assert all("api_key" not in item for item in listed["data"])
    assert all("sk-secret" not in str(item) for item in listed["data"])

    routed = client.put(
        "/admin/api/scene-routes",
        json={"scene": "chat", "config_id": config_id, "model": "demo-model"},
        headers=super_admin_headers,
    ).json()
    assert routed["data"]["scene"] == "chat"
