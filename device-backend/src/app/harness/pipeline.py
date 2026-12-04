"""统一 harness 管线（FR-010~013/FR-037）：路由 → 场景执行 → 安全过滤 → 记录。

所有非内置意图与云端能力都从这里进入；按 scene 分派 chat/qa/search_summary
等流程，失败/超时一律转换为可播报提示，绝不静默，也不阻塞本地时间管理。
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from typing import cast

from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.common import FAILED_REPLY, HarnessDelta, HarnessDone, HarnessResult
from app.harness.prompts import build_prompt
from app.harness.providers import UnavailableError, build_llm_provider
from app.harness.routing import resolve_route, scene_for_capability
from app.harness.safety import filter_output, filter_text
from app.harness.search import run_search_scene
from app.harness.stream import iter_sentences, one_chunk
from app.models.llm_record import VERDICT_BLOCKED, VERDICT_FILTERED, VERDICT_PASS
from app.models.provider import SCENE_SEARCH_SUMMARY
from app.services import llm_log
from app.services.conversation import history_context
from app.services.memory import memories_for_prompt
from app.services.users import get_user

logger = logging.getLogger(__name__)


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


async def _prepend(first: str, rest: AsyncIterator[str]) -> AsyncIterator[str]:
    yield first
    async for item in rest:
        yield item


async def stream_harness(
    db: Session,
    *,
    user_id: str,
    session_id: str | None,
    capability: str,
    text: str,
    location: str | None = None,
) -> AsyncIterator[HarnessDelta | HarnessDone]:
    """逐句产出可播报文本，结束时用 `HarnessDone` 携带完整结果。"""

    started = time.monotonic()
    scene = scene_for_capability(capability)
    resolved_location = (location if location is not None else settings.location_city).strip()
    user = get_user(db, user_id)
    wake_word = user.wake_word if user is not None else ""

    input_verdict, safe_input = filter_text(text, direction="input")
    if input_verdict == VERDICT_BLOCKED:
        item = llm_log.record(
            db,
            user_id=user_id,
            session_id=session_id,
            capability=capability,
            model="safety",
            prompt_summary=safe_input[:200],
            response_summary=safe_input[:200],
            latency_ms=_elapsed_ms(started),
            first_token_ms=0,
            safety_verdict=VERDICT_BLOCKED,
        )
        yield HarnessDelta(safe_input)
        yield HarnessDone(
            HarnessResult(
                text=safe_input,
                verdict=VERDICT_BLOCKED,
                failed=False,
                latency_ms=_elapsed_ms(started),
                model="safety",
                capability=capability,
                session_id=session_id,
                record_id=item.id,
                first_token_ms=0,
            )
        )
        return

    summary = history_context(db, session_id)

    if scene == SCENE_SEARCH_SUMMARY:
        outcome = await run_search_scene(
            db, query=safe_input, location=resolved_location, wake_word=wake_word
        )
        verdict, reply = filter_output(outcome.text)
        item = llm_log.record(
            db,
            user_id=user_id,
            session_id=session_id,
            capability=capability,
            model=outcome.model,
            prompt_summary=safe_input[:200],
            response_summary=reply[:200],
            latency_ms=_elapsed_ms(started),
            first_token_ms=_elapsed_ms(started),
            safety_verdict=verdict,
        )
        yield HarnessDelta(reply)
        yield HarnessDone(
            HarnessResult(
                text=reply,
                verdict=verdict,
                failed=outcome.failed,
                latency_ms=_elapsed_ms(started),
                model=outcome.model,
                capability=capability,
                session_id=session_id,
                record_id=item.id,
                first_token_ms=_elapsed_ms(started),
            )
        )
        return

    route = resolve_route(db, scene)
    model = route.model if route is not None else "default"
    prompt = build_prompt(
        scene,
        safe_input,
        memories=memories_for_prompt(db, user_id),
        summary=summary,
        location=resolved_location,
        wake_word=wake_word,
    )
    verdict = VERDICT_PASS
    failed = False
    parts: list[str] = []
    first_token_ms = 0

    try:
        async with asyncio.timeout(settings.llm_timeout_seconds):
            provider = build_llm_provider(db, scene)
            stream_factory = getattr(provider, "stream", None)
            if callable(stream_factory):
                iterator = cast(AsyncIterator[str], stream_factory(prompt))
                try:
                    first = await asyncio.wait_for(
                        iterator.__anext__(), timeout=settings.llm_first_token_timeout_seconds
                    )
                except StopAsyncIteration:
                    source = one_chunk("")
                else:
                    first_token_ms = _elapsed_ms(started)
                    source = _prepend(first, iterator)
            else:
                raw = await provider.complete(prompt)
                first_token_ms = _elapsed_ms(started)
                source = one_chunk(raw)

            async for piece in iter_sentences(source):
                piece_verdict, safe_piece = filter_output(piece)
                if piece_verdict == VERDICT_BLOCKED:
                    verdict = VERDICT_BLOCKED
                elif piece_verdict == VERDICT_FILTERED and verdict == VERDICT_PASS:
                    verdict = VERDICT_FILTERED
                if not safe_piece:
                    continue
                parts.append(safe_piece)
                yield HarnessDelta(safe_piece)
    except (UnavailableError, TimeoutError) as exc:
        logger.warning(
            "harness cloud failure scene=%s: %s: %s", scene, type(exc).__name__, exc
        )
        failed = True
        verdict = VERDICT_PASS
        parts = [FAILED_REPLY]
        yield HarnessDelta(FAILED_REPLY)
    except Exception:  # noqa: BLE001 - 未预期异常也必须提示，不静默
        logger.exception("harness unexpected failure scene=%s", scene)
        failed = True
        verdict = VERDICT_PASS
        parts = [FAILED_REPLY]
        yield HarnessDelta(FAILED_REPLY)

    reply = "".join(parts)
    item = llm_log.record(
        db,
        user_id=user_id,
        session_id=session_id,
        capability=capability,
        model=model,
        prompt_summary=safe_input[:200],
        response_summary=reply[:200],
        latency_ms=_elapsed_ms(started),
        first_token_ms=first_token_ms,
        safety_verdict=verdict,
    )
    yield HarnessDone(
        HarnessResult(
            text=reply,
            verdict=verdict,
            failed=failed,
            latency_ms=_elapsed_ms(started),
            model=model,
            capability=capability,
            session_id=session_id,
            record_id=item.id,
            first_token_ms=first_token_ms,
        )
    )


async def run_harness(
    db: Session,
    *,
    user_id: str,
    session_id: str | None,
    capability: str,
    text: str,
    location: str | None = None,
) -> HarnessResult:
    """执行一次云端能力调用并落库；任何失败都转换为可提示结果。"""

    done: HarnessResult | None = None
    async for event in stream_harness(
        db,
        user_id=user_id,
        session_id=session_id,
        capability=capability,
        text=text,
        location=location,
    ):
        if isinstance(event, HarnessDone):
            done = event.result
    assert done is not None
    return done
