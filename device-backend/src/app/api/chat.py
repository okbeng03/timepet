"""AI 陪伴 SSE 端点（FR-010~012/FR-027）：流式分片 + safety_verdict + 限额拒绝码。"""

from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import ChatLimitReachedError
from app.harness.common import HarnessDelta, HarnessDone, HarnessResult
from app.harness.pipeline import stream_harness
from app.harness.safety import filter_text
from app.harness.stream import sse
from app.models.conversation_turn import ROLE_ASSISTANT, ROLE_USER, SOURCE_API
from app.models.db import get_db
from app.services.conversation import append_turn, resolve_conversation
from app.services.usage_limit import check_limit, consume, get_or_create_limit, usage_snapshot
from app.ws.hub import hub

router = APIRouter()

# TODO:: 不应该由意图识别 capability 吗

class ChatRequest(BaseModel):
    """前端请求体；capability 决定 harness 场景路由。"""

    user_id: str
    text: str
    capability: Literal["chat", "qa", "search", "task_split"] = "chat"
    session_id: str | None = None
    location: str | None = None


@router.post("/chat")
async def chat(request: ChatRequest, db: Session = Depends(get_db)) -> StreamingResponse:
    """流式返回逐句文本；达限或拦截时返回结构化事件，前端据此切换播报态。"""

    async def generate() -> AsyncIterator[str]:
        limit = get_or_create_limit(db, request.user_id)
        try:
            check_limit(limit)
        except ChatLimitReachedError as exc:
            yield sse({"type": "limit", "code": "chat_limit_reached", "msg": exc.msg})
            return

        conversation = resolve_conversation(db, request.user_id, topic=request.capability)
        result: HarnessResult | None = None
        async for event in stream_harness(
            db,
            user_id=request.user_id,
            session_id=request.session_id or conversation.id,
            capability=request.capability,
            text=request.text,
            location=request.location,
        ):
            if isinstance(event, HarnessDelta):
                yield sse({"type": "delta", "text": event.text, "user_id": request.user_id})
            elif isinstance(event, HarnessDone):
                result = event.result
        assert result is not None

        safe_input = filter_text(request.text, direction="input")[1]
        append_turn(
            db,
            conversation,
            user_id=request.user_id,
            role=ROLE_USER,
            text=safe_input,
            raw_text=request.text if safe_input == request.text else None,
            capability=request.capability,
            source=SOURCE_API,
            llm_record_id=result.record_id,
            verdict=result.verdict,
            failed=result.failed,
            latency_ms=result.latency_ms,
        )
        append_turn(
            db,
            conversation,
            user_id=request.user_id,
            role=ROLE_ASSISTANT,
            text=result.text,
            capability=request.capability,
            source=SOURCE_API,
            llm_record_id=result.record_id,
            verdict=result.verdict,
            failed=result.failed,
        )

        yield sse(
            {
                "type": "done",
                "safety_verdict": result.verdict,
                "failed": result.failed,
                "session_id": conversation.id,
                "record_id": result.record_id,
            }
        )

        consume(limit, seconds=max(1, result.latency_ms // 1000), count=1)
        await hub.broadcast(
            "chat_limit",
            {"remaining": usage_snapshot(db, request.user_id)["remaining"]},
            request.user_id,
        )

    return StreamingResponse(generate(), media_type="text/event-stream")
