"""LLM 记录、标注、提示词版本契约（T113）。"""

from fastapi.testclient import TestClient


def _create_record(
    client: TestClient, headers: dict[str, str], record_id: str = "dev-rec-1"
) -> str:
    body = client.post(
        "/admin/api/llm-records",
        json={
            "device_record_id": record_id,
            "user_id": "u-1",
            "capability": "chat",
            "model": "demo",
            "prompt_summary": "你好",
            "response_summary": "你好呀",
            "safety_verdict": "pass",
        },
        headers=headers,
    ).json()
    assert body["code"] == 0
    return str(body["data"]["id"])


def test_llm_records_and_annotation(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    record_id = _create_record(client, admin_headers)
    listed = client.get(
        "/admin/api/llm-records", params={"capability": "chat"}, headers=admin_headers
    ).json()
    assert any(item["id"] == record_id for item in listed["data"])

    annotated = client.post(
        f"/admin/api/llm-records/{record_id}/annotate",
        json={"label": "good", "note": "回答合适"},
        headers=admin_headers,
    ).json()
    assert annotated["data"]["evaluation"]["label"] == "good"


def test_prompt_versions(client: TestClient, admin_headers: dict[str, str]) -> None:
    prompts = client.get(
        "/admin/api/prompts", params={"scope": "persona"}, headers=admin_headers
    ).json()
    assert prompts["data"]

    created = client.post(
        "/admin/api/prompts",
        json={"scope": "persona", "content": "你是孩子的伙伴，回答简短。"},
        headers=admin_headers,
    ).json()
    assert created["data"]["version"] == 2
    activated = client.post(
        f"/admin/api/prompts/{created['data']['id']}/activate", headers=admin_headers
    ).json()
    assert activated["data"]["active"] is True


def test_eval_run_and_result(client: TestClient, admin_headers: dict[str, str]) -> None:
    _create_record(client, admin_headers)
    started = client.post("/admin/api/eval/run", json={}, headers=admin_headers).json()
    assert started["data"]["status"] == "done"
    result = client.get(
        f"/admin/api/eval/runs/{started['data']['id']}", headers=admin_headers
    ).json()
    assert result["data"]["total"] >= 1
