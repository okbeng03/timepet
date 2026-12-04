"""任务拆分建议（FR-013）：失败回退不拆分，建议须经用户确认才生效。"""

import asyncio
import json
import logging
import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.prompts import build_prompt
from app.harness.providers import UnavailableError, build_llm_provider
from app.models.provider import SCENE_TASK_SPLIT
from app.services.users import get_user

logger = logging.getLogger(__name__)


def _parse_suggestions(raw: str) -> list[dict[str, Any]] | None:
    match = re.search(r"\[.*\]", raw, flags=re.DOTALL)
    if match is None:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, list):
        return None
    suggestions = [
        item
        for item in payload
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    ]
    return suggestions or None


async def suggest_split(
    db: Session,
    *,
    user_id: str,
    task_name: str,
    duration_minutes: int,
    memories: str = "",
) -> list[dict[str, Any]] | None:
    """根据记忆与经验评估子任务时长；云端失败时返回 None（不拆分）。"""

    user = get_user(db, user_id)
    prompt = build_prompt(
        SCENE_TASK_SPLIT,
        f"任务：{task_name}，计划时长：{duration_minutes} 分钟。请给出子任务与分钟数。",
        memories=memories,
        wake_word=user.wake_word if user is not None else "",
    )
    try:
        raw = await asyncio.wait_for(
            build_llm_provider(db, SCENE_TASK_SPLIT).complete(prompt),
            timeout=settings.llm_timeout_seconds,
        )
    except (UnavailableError, TimeoutError) as exc:
        logger.warning("task split unavailable, keep original task: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001 - 任何失败都不拆分
        logger.exception("task split unexpected failure: %s", exc)
        return None
    return _parse_suggestions(raw)
