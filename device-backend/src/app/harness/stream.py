"""流式播报（FR-035）：LLM 输出按句切分，逐句送 TTS，先出文本再看板。"""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from app.tts.piper_engine import SpeechPlayer

_SENTENCE_END = re.compile(r"(?<=[。！？!?；;\n])")


def split_sentences(text: str) -> list[str]:
    """按中英文句末标点切分；无标点时整段作为一句。"""

    pieces = [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]
    return pieces if pieces else ([text] if text.strip() else [])


def sse(payload: dict[str, Any]) -> str:
    """构造一条 SSE data 帧。"""

    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


async def iter_sentences(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    """把 token 级增量聚成句子后再下发，避免把半句话送进 TTS。"""

    buffer = ""
    async for chunk in chunks:
        if not chunk:
            continue
        buffer += chunk
        while True:
            match = _SENTENCE_END.search(buffer)
            if match is None:
                break
            piece = buffer[: match.end()].strip()
            buffer = buffer[match.end() :]
            if piece:
                yield piece
    if buffer.strip():
        yield buffer.strip()


async def one_chunk(text: str) -> AsyncIterator[str]:
    """把完整文本包装成单段流，兼容非流式 provider。"""

    if text:
        yield text


async def speak_stream(text: str, player: SpeechPlayer) -> None:
    """按句流式合成播报；无声播放器只记录文本。"""

    for sentence in split_sentences(text):
        await player.speak(sentence)
