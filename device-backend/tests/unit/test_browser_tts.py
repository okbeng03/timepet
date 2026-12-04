"""浏览器播报出口：WS 事件载荷、播报控制与模式选择。"""

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.core.config import settings
from app.tts.piper_engine import (
    NullPlayer,
    RemotePlayer,
    build_default_player,
    strip_emojis,
    voice_user_id,
)


@pytest.fixture()
def broadcast_events(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict, str | None]]:
    events: list[tuple[str, dict, str | None]] = []

    async def fake_broadcast(
        event_type: str, payload: dict, user_id: str | None = None
    ) -> None:
        events.append((event_type, payload, user_id))

    monkeypatch.setattr("app.tts.piper_engine.hub.broadcast", fake_broadcast)
    return events


async def test_remote_player_speak_includes_prompt_and_user(
    broadcast_events: list[tuple[str, dict, str | None]],
) -> None:
    player = RemotePlayer()
    token = voice_user_id.set("user-1")
    try:
        await player.speak("你好呀。")
    finally:
        voice_user_id.reset(token)

    assert broadcast_events == [
        ("voice_speak", {"text": "你好呀。", "prompt": False, "phase": "speaking"}, "user-1")
    ]


async def test_remote_player_speak_stream_emits_sequenced_events(
    broadcast_events: list[tuple[str, dict, str | None]],
) -> None:
    async def chunks() -> AsyncIterator[str]:
        yield "巴黎"
        yield "是法国首都。"

    await RemotePlayer().speak_stream(chunks())

    assert [event[1] for event in broadcast_events] == [
        {
            "text": "巴黎",
            "prompt": False,
            "phase": "speaking",
            "stream": True,
            "seq": 0,
            "final": False,
        },
        {
            "text": "是法国首都。",
            "prompt": False,
            "phase": "speaking",
            "stream": True,
            "seq": 1,
            "final": True,
        },
    ]


def test_strip_emojis_removes_emoji_sequences() -> None:
    assert strip_emojis("你好🌟✨❤️🇫🇷👩‍👩‍👧‍👦") == "你好"


async def test_remote_player_speak_strips_emoji(
    broadcast_events: list[tuple[str, dict, str | None]],
) -> None:
    await RemotePlayer().speak("你好呀🌟")

    assert [event[1]["text"] for event in broadcast_events] == ["你好呀"]


async def test_remote_player_speak_stream_skips_emoji_only_chunks(
    broadcast_events: list[tuple[str, dict, str | None]],
) -> None:
    async def chunks() -> AsyncIterator[str]:
        yield "巴黎🌍"
        yield "✨"
        yield "是法国首都。"

    await RemotePlayer().speak_stream(chunks())

    assert [event[1]["text"] for event in broadcast_events] == ["巴黎", "是法国首都。"]


async def test_prompt_player_event(broadcast_events: list[tuple[str, dict, str | None]]) -> None:
    await RemotePlayer(prompt=True).speak("还没讲完，要打断吗？")
    assert broadcast_events[0][1]["prompt"] is True


async def test_remote_player_control_events(
    broadcast_events: list[tuple[str, dict, str | None]],
) -> None:
    player = RemotePlayer()
    player.pause()
    player.resume()
    player.interrupt()
    await asyncio.sleep(0)

    assert [(event[0], event[1]["action"]) for event in broadcast_events] == [
        ("voice_control", "pause"),
        ("voice_control", "resume"),
        ("voice_control", "interrupt"),
    ]


def test_tts_mode_selects_player(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "tts_mode", "browser")
    assert isinstance(build_default_player(), RemotePlayer)
    assert build_default_player(prompt=True).prompt is True  # type: ignore[attr-defined]

    monkeypatch.setattr(settings, "tts_mode", "off")
    assert isinstance(build_default_player(), NullPlayer)
