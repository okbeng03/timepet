"""AI 陪伴全链路（T082）：闲聊/问答/检索/限额/失败提示与离线降级。"""

import json

import pytest
from fastapi.testclient import TestClient

from app.harness import providers
from app.services.llm_log import list_records
from app.services.usage_limit import get_or_create_limit


class StubLLM:
    async def complete(self, prompt: str, **kwargs: object) -> str:
        return "你好呀，我们一起来想个好玩的办法。天空蓝蓝的，真好看！"


class DownLLM:
    async def complete(self, prompt: str, **kwargs: object) -> str:
        raise providers.UnavailableError("offline")


def _events(response: object) -> list[dict[str, object]]:
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.iter_lines()  # type: ignore[attr-defined]
        if line.startswith("data: ")
    ]


@pytest.mark.parametrize("capability", ["chat", "qa", "search"])
def test_capabilities_stream_and_log(
    client: TestClient, db_session: object, capability: str
) -> None:
    providers.set_llm_override(StubLLM())
    response = client.post(
        "/api/chat",
        json={"user_id": "u-a", "text": "你好", "capability": capability},
    )
    assert response.status_code == 200
    assert any(event.get("type") == "done" for event in _events(response))
    records = list_records(db_session, "u-a")  # type: ignore[arg-type]
    assert any(record.capability == capability for record in records)
    providers.set_llm_override(None)


def test_offline_ai_reports_unavailable_and_keeps_local(
    client: TestClient, db_session: object
) -> None:
    providers.set_llm_override(DownLLM())
    response = client.post(
        "/api/chat",
        json={"user_id": "u-b", "text": "陪我聊天", "capability": "chat"},
    )
    text = "".join(str(event.get("text", "")) for event in _events(response))
    assert "暂时" in text
    # 本地时间管理功能不受云端不可用影响
    assert client.get("/api/status-summary?user_id=u-b").status_code == 200
    providers.set_llm_override(None)


def test_usage_watermark_advances_after_recovery(
    client: TestClient, db_session: object
) -> None:
    providers.set_llm_override(DownLLM())
    client.post(
        "/api/chat",
        json={"user_id": "u-c", "text": "第一次", "capability": "chat"},
    )
    providers.set_llm_override(StubLLM())
    client.post(
        "/api/chat",
        json={"user_id": "u-c", "text": "第二次", "capability": "chat"},
    )
    limit = get_or_create_limit(db_session, "u-c")  # type: ignore[arg-type]
    assert limit.used_count_today == 2
    assert len(list_records(db_session, "u-c")) == 2  # type: ignore[arg-type]
    providers.set_llm_override(None)


def test_limit_redirects_to_tasks(client: TestClient, db_session: object) -> None:
    limit = get_or_create_limit(db_session, "u-d")  # type: ignore[arg-type]
    limit.daily_chat_count = 1
    limit.used_count_today = 1
    db_session.commit()  # type: ignore[attr-defined]
    events = _events(
        client.post(
            "/api/chat",
            json={"user_id": "u-d", "text": "再聊", "capability": "chat"},
        )
    )
    assert any(event.get("code") == "chat_limit_reached" for event in events)
