"""标注 → 沉淀样例 → 手动评估 → 结果/中断续跑（T146）。"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _record(client: TestClient, headers: dict[str, str]) -> str:
    return str(
        client.post(
            "/admin/api/llm-records",
            json={
                "device_record_id": "flow-rec-1",
                "capability": "qa",
                "model": "demo",
                "prompt_summary": "天空为什么蓝",
                "response_summary": "光的散射",
                "safety_verdict": "pass",
            },
            headers=headers,
        ).json()["data"]["id"]
    )


def test_annotation_to_eval_result(
    client: TestClient, admin_headers: dict[str, str], db_session: Session
) -> None:
    record_id = _record(client, admin_headers)
    client.post(
        f"/admin/api/llm-records/{record_id}/annotate",
        json={"label": "good", "note": "合适"},
        headers=admin_headers,
    )

    cases = client.get("/admin/api/eval/cases", headers=admin_headers).json()
    assert any(case["record_id"] == record_id for case in cases["data"])

    run = client.post(
        "/admin/api/eval/run", json={"stop_after": 1}, headers=admin_headers
    ).json()["data"]
    assert run["status"] == "stopped"
    resumed = client.post(
        f"/admin/api/eval/runs/{run['id']}/resume", headers=admin_headers
    ).json()["data"]
    assert resumed["status"] == "done"
    result = client.get(
        f"/admin/api/eval/runs/{run['id']}", headers=admin_headers
    ).json()["data"]
    assert result["total"] >= 1
    assert any(item["label"] == "good" for item in result["results"])
