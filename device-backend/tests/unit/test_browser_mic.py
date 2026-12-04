"""单元测试：浏览器麦克风调试会话（T0xx，默认关闭）。"""

from contextlib import nullcontext
from typing import Any

import pytest

from app.voice.browser_mic import BrowserMicSession


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.closed: int | None = None

    async def send_json(self, data: dict[str, Any]) -> None:
        self.sent.append(data)

    async def close(self, code: int = 1000) -> None:
        self.closed = code


class FakeAsr:
    def __init__(self, *, fail: bool = False, text: str = "小卡小卡，现在几点") -> None:
        self.fail = fail
        self.text = text
        self.started = False
        self.keywords: list[str] = []
        self.fed: list[bytes] = []

    def start(self) -> None:
        if self.fail:
            raise RuntimeError("模型未配置")
        self.started = True

    def set_keywords(self, phrases: list[str]) -> None:
        self.keywords = phrases

    def accept(self, pcm: bytes) -> str | None:
        self.fed.append(pcm)
        return None

    def final(self) -> str:
        return self.text


class FakeEndpointer:
    def __init__(self) -> None:
        self.pushed: list[bytes] = []
        self.ended = True

    def push(self, pcm: bytes) -> bool:
        self.pushed.append(pcm)
        return self.ended


class FakeFlow:
    def __init__(self) -> None:
        self.texts: list[str] = []

    async def handle(self, text: str) -> Any:
        self.texts.append(text)

        class Result:
            status = "success"
            user_id = "u1"
            matched_phrase = text

        return Result()


def build_session(
    *,
    asr: FakeAsr | None = None,
    endpointer: FakeEndpointer | None = None,
    flow: FakeFlow | None = None,
) -> tuple[BrowserMicSession, FakeWebSocket, FakeAsr, FakeFlow]:
    websocket = FakeWebSocket()
    fake_asr = asr or FakeAsr()
    fake_flow = flow or FakeFlow()
    session = BrowserMicSession(
        websocket,  # type: ignore[arg-type]
        asr=fake_asr,
        endpointer=endpointer or FakeEndpointer(),
        session_factory=lambda: nullcontext(object()),
        flow_factory=lambda _db: fake_flow,
        keywords_provider=lambda: ["小卡小卡", "皮皮鲁"],
    )
    return session, websocket, fake_asr, fake_flow


async def test_start_sends_ready_and_loads_keywords() -> None:
    session, websocket, asr, _ = build_session()

    assert await session.start() is True

    assert websocket.sent[0] == {"type": "ready"}
    assert asr.keywords == ["小卡小卡", "皮皮鲁"]


async def test_start_failure_sends_friendly_error() -> None:
    session, websocket, _, _ = build_session(asr=FakeAsr(fail=True))

    assert await session.start() is False

    assert websocket.sent[0]["type"] == "error"
    assert "模型" in websocket.sent[0]["message"]
    assert websocket.closed == 1011


async def test_audio_chunk_triggers_asr_and_wake_flow() -> None:
    session, websocket, asr, flow = build_session()

    await session.start()
    await session.feed(b"\x00\x00" * 1600)

    assert asr.fed == [b"\x00\x00" * 1600]
    assert flow.texts == ["小卡小卡，现在几点"]
    types = [message["type"] for message in websocket.sent]
    assert types == ["ready", "asr_final", "wake_result"]
    assert websocket.sent[-1]["user_id"] == "u1"


async def test_empty_final_text_does_not_run_flow() -> None:
    session, websocket, _, flow = build_session(asr=FakeAsr(text=""))

    await session.start()
    await session.feed(b"\x00\x00" * 1600)

    assert flow.texts == []
    assert websocket.sent[-1] == {"type": "asr_final", "text": ""}


async def test_feed_before_ready_is_ignored() -> None:
    session, websocket, asr, _ = build_session()

    await session.feed(b"\x00\x00" * 1600)

    assert asr.fed == []
    assert websocket.sent == []


def test_keywords_come_from_users() -> None:
    """真实用户查询由 _refresh_keywords 完成；此处验证会话可构造。"""

    session, _, _, _ = build_session()
    assert session is not None


@pytest.mark.parametrize("pcm", [b"", b"\x00\x01"])
async def test_short_or_empty_chunks_do_not_crash(pcm: bytes) -> None:
    session, _, _, _ = build_session()
    await session.start()
    await session.feed(pcm)
