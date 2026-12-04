"""界面配置、校验与同步状态契约（T114）。"""

from fastapi.testclient import TestClient

FOUR_COMBOS = {
    "viewport": {"width": 800, "height": 480, "orientation": "landscape", "pixelRatio": 1},
    "themes": ["default"],
    "definitions": {},
    "background": {"type": "color", "color": "#F7F3EA"},
    "layouts": [
        {
            "mode": mode,
            "layout": layout,
            "panels": {
                "header": {"bounds": [0, 0, 800, 40], "children": []},
                "body": {"bounds": [0, 40, 800, 400], "children": []},
                "footer": {"bounds": [0, 440, 800, 40], "children": []},
            },
        }
        for mode in ("normal", "focus")
        for layout in ("single", "dual")
    ],
    "transitions": {"default": {"duration": 300, "easing": "ease-in-out"}, "rules": []},
}


def test_ui_schema_validate_and_publish(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    valid = client.post(
        "/admin/api/ui/schema/validate", json=FOUR_COMBOS, headers=admin_headers
    ).json()
    assert valid["data"]["valid"] is True

    invalid = client.post(
        "/admin/api/ui/schema/validate", json={"layouts": []}, headers=admin_headers
    ).json()
    assert invalid["data"]["valid"] is False
    assert invalid["data"]["errors"]

    published = client.put(
        "/admin/api/ui/schema", json={"definition": FOUR_COMBOS}, headers=admin_headers
    ).json()
    assert published["data"]["version"] == 2
    active = client.get("/admin/api/ui/schema", headers=admin_headers).json()
    assert active["data"]["version"] == 2
    assert len(active["data"]["definition"]["layouts"]) == 4


def test_themes_components_and_sync_status(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    theme = client.post(
        "/admin/api/ui/themes",
        json={"name": "night", "tokens": {"colors": {"primary": "#333333"}}},
        headers=admin_headers,
    ).json()
    assert theme["data"]["name"] == "night"
    themes = client.get("/admin/api/ui/themes", headers=admin_headers).json()
    assert any(item["name"] == "night" for item in themes["data"])

    component = client.post(
        "/admin/api/ui/components",
        json={"key": "pet", "level": 2, "name": "pet-l2", "path": "pet-l2", "panels": ["body"]},
        headers=admin_headers,
    ).json()
    assert component["data"]["level"] == 2
    components = client.get("/admin/api/ui/components", headers=admin_headers).json()
    assert any(item["key"] == "pet" and item["level"] == 2 for item in components["data"])

    status = client.get("/admin/api/sync/status", headers=admin_headers).json()
    assert status["data"]["version"] >= 2
