"""WakeAttempt 记录与误/漏唤醒统计（FR-030）。"""

from datetime import datetime
from typing import Any, Literal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.wake_attempt import (
    CONTEXT_UNKNOWN,
    OUTCOME_AMBIGUOUS,
    OUTCOME_FALSE_ACCEPT,
    OUTCOME_NO_MATCH,
    OUTCOME_SUCCESS,
    WakeAttempt,
)

WakeOutcome = Literal["success", "no_match", "false_accept", "ambiguous"]


def record_attempt(
    db: Session,
    *,
    user_id: str | None,
    matched_phrase: str,
    outcome: WakeOutcome,
    utterance_text: str | None = None,
    context: str = CONTEXT_UNKNOWN,
    similarity: float = 0.0,
    nearest_wake_word: str | None = None,
    had_command: bool = True,
    latency_ms: int = 0,
) -> WakeAttempt:
    """记录一次判定；仅存识别文本与元数据，不落音频。"""

    attempt = WakeAttempt(
        user_id=user_id,
        matched_phrase=matched_phrase,
        utterance_text=utterance_text,
        outcome=outcome,
        context=context,
        similarity=max(0.0, min(similarity, 1.0)),
        nearest_wake_word=nearest_wake_word,
        had_command=had_command,
        latency_ms=max(0, latency_ms),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


def wake_attempt_stats(
    db: Session,
    *,
    user_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict[str, Any]:
    """统计口径（FR-030）：
    - 误唤醒率 = false_accept / 待机期有效语音片段数（success + no_match + false_accept）
    - 漏唤醒率 = no_match / (no_match + success)
    - 并发歧义（ambiguous）单独计数，不参与两率
    """

    stmt = select(
        func.sum(case((WakeAttempt.outcome == OUTCOME_SUCCESS, 1), else_=0)),
        func.sum(case((WakeAttempt.outcome == OUTCOME_NO_MATCH, 1), else_=0)),
        func.sum(case((WakeAttempt.outcome == OUTCOME_FALSE_ACCEPT, 1), else_=0)),
        func.sum(case((WakeAttempt.outcome == OUTCOME_AMBIGUOUS, 1), else_=0)),
    )
    if user_id is not None:
        stmt = stmt.where(WakeAttempt.user_id == user_id)
    if since is not None:
        stmt = stmt.where(WakeAttempt.created_at >= since)
    if until is not None:
        stmt = stmt.where(WakeAttempt.created_at < until)

    row = db.execute(stmt).one()
    success, no_match, false_accept, ambiguous = (int(value or 0) for value in row)

    standby_samples = success + no_match + false_accept
    wake_samples = success + no_match

    return {
        "success": success,
        "no_match": no_match,
        "false_accept": false_accept,
        "ambiguous": ambiguous,
        "total": standby_samples + ambiguous,
        "false_accept_rate": (false_accept / standby_samples) if standby_samples else None,
        "miss_rate": (no_match / wake_samples) if wake_samples else None,
    }
