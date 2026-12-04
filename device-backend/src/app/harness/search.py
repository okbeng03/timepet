"""联网检索场景（FR-012/FR-023）：域名黑名单、结果安全过滤、适龄摘要。"""

import asyncio
import logging
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.common import FAILED_REPLY
from app.harness.prompts import build_prompt
from app.harness.providers import UnavailableError, build_llm_provider, build_search_provider
from app.harness.safety import filter_text
from app.models.llm_record import VERDICT_BLOCKED

logger = logging.getLogger(__name__)

NO_RESULT_REPLY = "我暂时没找到合适资料，我们再问问别的问题吧"
SEARCH_UNAVAILABLE_REPLY = "我暂时不能上网查，等一下再试试吧"
SEARCH_MODEL = "search"
_FILTER_DETAIL_LIMIT = 10
_WEATHER_KEYWORDS = ("天气", "气温", "温度", "下雨", "降雨", "预报")


@dataclass(frozen=True)
class SearchSceneOutcome:
    """检索场景结果；日志、安全输出过滤与记录由 run_harness 统一处理。"""

    text: str
    model: str
    failed: bool


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def _domain_allowed(url: str) -> bool:
    host = _host(url)
    if not host:
        return False
    blacklist = [
        item.strip().lower()
        for item in settings.search_domain_blacklist.split(",")
        if item.strip()
    ]
    return not any(host == domain or host.endswith(f".{domain}") for domain in blacklist)


def _safe_results(results: list[dict[str, str]]) -> list[dict[str, str]]:
    safe: list[dict[str, str]] = []
    details: list[str] = []
    kept: list[str] = []
    blacklist_blocked = 0
    invalid_blocked = 0
    safety_blocked = 0

    def note(message: str) -> None:
        if len(details) < _FILTER_DETAIL_LIMIT:
            details.append(message)

    for item in results:
        url = item.get("url", "")
        title = item.get("title", "")
        snippet = item.get("snippet", "")
        host = _host(url)
        if not host:
            invalid_blocked += 1
            note(f"invalid_url url={url[:200]} title={title[:80]}")
            continue
        if not _domain_allowed(url):
            blacklist_blocked += 1
            note(f"blacklist host={host} url={url[:200]} title={title[:80]}")
            continue
        title_verdict, safe_title = filter_text(title, direction="input")
        snippet_verdict, safe_snippet = filter_text(snippet, direction="input")
        blocked_field = (
            "title"
            if title_verdict == VERDICT_BLOCKED
            else "snippet"
            if snippet_verdict == VERDICT_BLOCKED
            else ""
        )
        if blocked_field:
            safety_blocked += 1
            note(
                f"safety field={blocked_field} url={url[:200]} title={title[:80]}"
            )
            continue
        safe.append({"title": safe_title, "url": url, "snippet": safe_snippet})
        if len(kept) < _FILTER_DETAIL_LIMIT:
            kept.append(
                f"title={safe_title[:80]} url={url[:200]} snippet={safe_snippet[:200]}"
            )

    logger.info(
        "search filter summary total=%d allowed=%d blacklist_blocked=%d "
        "invalid_blocked=%d safety_blocked=%d blacklist=%s",
        len(results),
        len(safe),
        blacklist_blocked,
        invalid_blocked,
        safety_blocked,
        settings.search_domain_blacklist,
    )
    for detail in details:
        logger.info("search filter dropped: %s", detail)
    for detail in kept:
        logger.info("search filter kept: %s", detail)
    hidden = blacklist_blocked + invalid_blocked + safety_blocked - len(details)
    if hidden > 0:
        logger.info("search filter dropped: ... %d more", hidden)
    if len(safe) > len(kept):
        logger.info("search filter kept: ... %d more", len(safe) - len(kept))
    return safe


def _search_query(query: str, location: str) -> str:
    """天气类查询补上所在地；用户已说出城市时不重复添加。"""

    if not location or location in query:
        return query
    if any(word in query for word in _WEATHER_KEYWORDS):
        return f"{query}，所在地：{location}"
    return query


async def run_search_scene(
    db: Session, *, query: str, location: str = "", wake_word: str = ""
) -> SearchSceneOutcome:
    """执行检索并生成摘要；任何失败都返回可播报文案，不自己记日志。"""

    effective_query = _search_query(query, location)
    logger.info(
        "search query=%s location=%s effective_query=%s",
        query[:200],
        location[:80],
        effective_query[:200],
    )
    try:
        provider = build_search_provider(db)
        results = await provider.search(effective_query)
        logger.info("search provider returned results=%d", len(results))
    except UnavailableError as exc:
        logger.warning("search unavailable: %s", exc)
        return SearchSceneOutcome(SEARCH_UNAVAILABLE_REPLY, SEARCH_MODEL, True)
    except Exception:  # noqa: BLE001 - 未预期异常也必须提示，不静默
        logger.exception("search unexpected failure")
        return SearchSceneOutcome(SEARCH_UNAVAILABLE_REPLY, SEARCH_MODEL, True)

    allowed = _safe_results(results)
    if not allowed:
        return SearchSceneOutcome(NO_RESULT_REPLY, SEARCH_MODEL, True)

    prompt = build_prompt(
        "search_summary",
        query,
        location=location,
        wake_word=wake_word,
        context={"results": allowed[:5]},
    )
    started = time.monotonic()
    try:
        summary = await asyncio.wait_for(
            build_llm_provider(db, "search_summary").complete(prompt),
            timeout=settings.llm_timeout_seconds,
        )
    except (UnavailableError, TimeoutError) as exc:
        logger.warning("search summary failure scene=search_summary: %s", exc)
        return SearchSceneOutcome(FAILED_REPLY, SEARCH_MODEL, True)
    except Exception:  # noqa: BLE001
        logger.exception("search summary unexpected failure scene=search_summary")
        return SearchSceneOutcome(FAILED_REPLY, SEARCH_MODEL, True)

    logger.debug("search scene finished in %dms", int((time.monotonic() - started) * 1000))
    return SearchSceneOutcome(f"我去查了一下。{summary}", SEARCH_MODEL, False)
