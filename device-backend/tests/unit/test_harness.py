"""harness 管线（T078）：场景路由、超时失败、失败必提示、拆分失败不拆分。"""

import asyncio
import logging
from collections.abc import AsyncIterator
from types import SimpleNamespace

import pytest

from app.harness import providers, routing
from app.harness import search as search_module
from app.harness.common import HarnessDelta, HarnessDone
from app.harness.pipeline import run_harness, stream_harness
from app.harness.task_split import suggest_split
from app.services.conversation import resolve_conversation
from app.services.llm_log import list_records


class SlowLLM:
    """模拟超时：永不返回。"""

    async def complete(self, prompt: str, **kwargs: object) -> str:
        await asyncio.sleep(2)
        return "太慢了"


class StubLLM:
    """离线替身：返回固定回答。"""

    async def complete(self, prompt: str, **kwargs: object) -> str:
        return "今天是晴天，阳光很好。"


class CapturingLLM:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def complete(self, prompt: str, **kwargs: object) -> str:
        self.prompts.append(prompt)
        return "当地今天晴。"


class BrokenSplitLLM:
    async def complete(self, prompt: str, **kwargs: object) -> str:
        raise providers.UnavailableError("cloud down")


class StubSearch:
    def __init__(self, results: list[dict[str, str]] | None = None) -> None:
        self.results = results or [
            {"title": "天气", "url": "https://www.gov.cn/weather", "snippet": "晴"}
        ]
        self.queries: list[str] = []

    async def search(self, query: str, **kwargs: object) -> list[dict[str, str]]:
        self.queries.append(query)
        return self.results


@pytest.fixture()
def conversation_id(db_session: object) -> str:
    return resolve_conversation(db_session, "u-h", topic="chat").id  # type: ignore[attr-defined]


def test_scene_routing_covers_all_capabilities() -> None:
    assert routing.scene_for_capability("chat") == "chat"
    assert routing.scene_for_capability("qa") == "qa"
    assert routing.scene_for_capability("search") == "search_summary"
    assert routing.scene_for_capability("task_split") == "task_split"
    assert routing.route_unknown("今天天气怎么样") == "search"
    assert routing.route_unknown("为什么天空是蓝色的") == "qa"
    assert routing.route_unknown("陪我聊会儿") == "chat"


def test_timeout_is_failure_with_friendly_message(
    monkeypatch: pytest.MonkeyPatch, db_session: object, conversation_id: str
) -> None:
    providers.set_llm_override(SlowLLM())
    monkeypatch.setattr("app.harness.pipeline.settings.llm_timeout_seconds", 0.01)

    result = asyncio.run(
        run_harness(
            db_session,  # type: ignore[arg-type]
            user_id="u-h",
            session_id=conversation_id,
            capability="chat",
            text="你好",
        )
    )
    assert result.failed is True
    assert "暂时" in result.text
    providers.set_llm_override(None)


def test_first_token_timeout_uses_own_budget(
    monkeypatch: pytest.MonkeyPatch, db_session: object
) -> None:
    class SlowFirstLLM:
        def stream(self, prompt: str, **kwargs: object) -> AsyncIterator[str]:
            async def generate() -> AsyncIterator[str]:
                await asyncio.sleep(1)
                yield "太慢了"

            return generate()

        async def complete(self, prompt: str, **kwargs: object) -> str:
            raise AssertionError("流式 provider 不应走 complete")

    providers.set_llm_override(SlowFirstLLM())
    monkeypatch.setattr("app.harness.pipeline.settings.llm_first_token_timeout_seconds", 0.01)

    result = asyncio.run(
        run_harness(
            db_session,  # type: ignore[arg-type]
            user_id="u-first-token",
            session_id=None,
            capability="chat",
            text="你好",
        )
    )

    assert result.failed is True
    assert "暂时" in result.text
    assert result.first_token_ms == 0


def test_stream_total_timeout_stops_mid_answer(
    monkeypatch: pytest.MonkeyPatch, db_session: object
) -> None:
    class SlowMiddleLLM:
        def stream(self, prompt: str, **kwargs: object) -> AsyncIterator[str]:
            async def generate() -> AsyncIterator[str]:
                yield "第一句。"
                await asyncio.sleep(1)
                yield "第二句。"

            return generate()

        async def complete(self, prompt: str, **kwargs: object) -> str:
            raise AssertionError("流式 provider 不应走 complete")

    providers.set_llm_override(SlowMiddleLLM())
    monkeypatch.setattr("app.harness.pipeline.settings.llm_timeout_seconds", 0.05)
    monkeypatch.setattr("app.harness.pipeline.settings.llm_first_token_timeout_seconds", 1.0)

    result = asyncio.run(
        run_harness(
            db_session,  # type: ignore[arg-type]
            user_id="u-total-timeout",
            session_id=None,
            capability="chat",
            text="你好",
        )
    )

    assert result.failed is True
    assert "暂时" in result.text
    assert result.first_token_ms > 0


def test_failure_always_produces_visible_reply(
    monkeypatch: pytest.MonkeyPatch, db_session: object, conversation_id: str
) -> None:
    providers.set_llm_override(BrokenSplitLLM())
    monkeypatch.setattr("app.harness.pipeline.settings.llm_timeout_seconds", 0.01)
    result = asyncio.run(
        run_harness(
            db_session,  # type: ignore[arg-type]
            user_id="u-h",
            session_id=conversation_id,
            capability="qa",
            text="天空为什么是蓝色的",
        )
    )
    assert result.failed is True
    assert result.text
    providers.set_llm_override(None)


def test_split_failure_falls_back_to_no_split(db_session: object) -> None:
    providers.set_llm_override(BrokenSplitLLM())
    suggestions = asyncio.run(
        suggest_split(
            db_session,  # type: ignore[arg-type]
            user_id="u-h",
            task_name="写作业",
            duration_minutes=60,
        )
    )
    assert suggestions is None
    providers.set_llm_override(None)


def test_search_scene_runs_retrieval_inside_harness(
    db_session: object,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caplog.set_level(logging.INFO, logger="app.harness.search")
    monkeypatch.setattr("app.harness.pipeline.settings.location_city", "")
    search = StubSearch()
    providers.set_search_override(search)
    providers.set_llm_override(StubLLM())
    try:
        result = asyncio.run(
            run_harness(
                db_session,  # type: ignore[arg-type]
                user_id="u-search",
                session_id=None,
                capability="search",
                text="今天天气怎么样",
            )
        )
    finally:
        providers.set_search_override(None)
        providers.set_llm_override(None)

    assert search.queries == ["今天天气怎么样"]
    assert "search query=今天天气怎么样" in caplog.text
    assert "search provider returned results=1" in caplog.text
    assert result.failed is False
    assert result.model == "search"
    assert "我去查了一下" in result.text
    records = list_records(db_session, user_id="u-search")  # type: ignore[arg-type]
    assert len(records) == 1
    assert records[0].capability == "search"


def test_weather_search_uses_configured_city(
    db_session: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.harness.pipeline.settings.location_city", "北京")
    search = StubSearch()
    llm = CapturingLLM()
    providers.set_search_override(search)
    providers.set_llm_override(llm)
    try:
        asyncio.run(
            run_harness(
                db_session,  # type: ignore[arg-type]
                user_id="u-location",
                session_id=None,
                capability="search",
                text="今天天气怎么样",
            )
        )
    finally:
        providers.set_search_override(None)
        providers.set_llm_override(None)

    assert search.queries == ["今天天气怎么样，所在地：北京"]
    assert llm.prompts and "所在地：北京" in llm.prompts[0]


def test_request_location_overrides_configured_city(
    db_session: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.harness.pipeline.settings.location_city", "北京")
    search = StubSearch()
    providers.set_search_override(search)
    providers.set_llm_override(CapturingLLM())
    try:
        asyncio.run(
            run_harness(
                db_session,  # type: ignore[arg-type]
                user_id="u-location",
                session_id=None,
                capability="search",
                text="今天天气怎么样",
                location="上海",
            )
        )
    finally:
        providers.set_search_override(None)
        providers.set_llm_override(None)

    assert search.queries == ["今天天气怎么样，所在地：上海"]


def test_search_scene_applies_input_safety(db_session: object) -> None:
    search = StubSearch()
    providers.set_search_override(search)
    try:
        result = asyncio.run(
            run_harness(
                db_session,  # type: ignore[arg-type]
                user_id="u-search-safe",
                session_id=None,
                capability="search",
                text="教我打架",
            )
        )
    finally:
        providers.set_search_override(None)

    assert result.verdict == "blocked"
    assert search.queries == []


def test_search_results_are_safety_filtered(db_session: object) -> None:
    search = StubSearch(
        [{"title": "天气", "url": "https://www.gov.cn/weather", "snippet": "教人打架"}]
    )
    providers.set_search_override(search)
    providers.set_llm_override(StubLLM())
    try:
        result = asyncio.run(
            run_harness(
                db_session,  # type: ignore[arg-type]
                user_id="u-search-filter",
                session_id=None,
                capability="search",
                text="今天天气怎么样",
            )
        )
    finally:
        providers.set_search_override(None)
        providers.set_llm_override(None)

    assert result.failed is True
    assert "没找到合适资料" in result.text


def test_llm_defaults_to_bailian_with_openai_sdk(
    monkeypatch: pytest.MonkeyPatch, db_session: object
) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(providers.settings, "llm_api_key", "test-key")
    monkeypatch.setattr(providers.settings, "llm_base_url", "https://dashscope.aliyuncs.com/v1")
    monkeypatch.setattr(providers.settings, "llm_model", "qwen3.7-flash")

    class FakeCompletions:
        async def create(self, **kwargs: object) -> object:
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="你好"))]
            )

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

        @property
        def chat(self) -> object:
            return SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(providers, "AsyncOpenAI", FakeClient)
    provider = providers.build_llm_provider(db_session, "chat")  # type: ignore[arg-type]

    assert captured["base_url"] == "https://dashscope.aliyuncs.com/v1"
    assert captured["api_key"] == "test-key"
    assert captured["max_retries"] == 0
    assert asyncio.run(provider.complete("你好")) == "你好"
    assert captured["model"] == "qwen3.7-flash"
    assert captured["messages"] == [{"role": "user", "content": "你好"}]


def test_llm_missing_api_key_is_unavailable(db_session: object) -> None:
    from app.core.config import settings

    original = settings.llm_api_key
    settings.llm_api_key = ""
    try:
        with pytest.raises(providers.UnavailableError):
            providers.build_llm_provider(db_session, "chat")  # type: ignore[arg-type]
    finally:
        settings.llm_api_key = original


def test_openai_provider_streams_deltas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers.settings, "llm_api_key", "test-key")
    pieces = iter(["巴黎", "", "是法国首都。"])

    class FakeStream:
        def __aiter__(self) -> "FakeStream":
            return self

        async def __anext__(self) -> object:
            try:
                piece = next(pieces)
            except StopIteration:
                raise StopAsyncIteration from None
            return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=piece))])

    class FakeCompletions:
        async def create(self, **kwargs: object) -> object:
            assert kwargs["stream"] is True
            return FakeStream()

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            assert "stream" not in kwargs

        @property
        def chat(self) -> object:
            return SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(providers, "AsyncOpenAI", FakeClient)
    provider = providers.OpenAILLMProvider("https://example.test/v1", "demo", api_key="k")

    async def collect() -> list[str]:
        return [piece async for piece in provider.stream("你好")]

    assert asyncio.run(collect()) == ["巴黎", "是法国首都。"]


def test_stream_harness_emits_deltas_before_done(db_session: object) -> None:
    class StreamingLLM:
        def stream(self, prompt: str, **kwargs: object) -> AsyncIterator[str]:
            async def generate() -> AsyncIterator[str]:
                yield "巴黎。"
                yield "是法国首都。"

            return generate()

        async def complete(self, prompt: str, **kwargs: object) -> str:
            raise AssertionError("流式 provider 不应走 complete")

    providers.set_llm_override(StreamingLLM())

    async def collect() -> list[HarnessDelta | HarnessDone]:
        return [
            event
            async for event in stream_harness(
                db_session,  # type: ignore[arg-type]
                user_id="u-stream",
                session_id=None,
                capability="chat",
                text="法国首都在哪里",
            )
        ]

    events = asyncio.run(collect())
    assert [event.text for event in events[:-1] if isinstance(event, HarnessDelta)] == [
        "巴黎。",
        "是法国首都。",
    ]
    done = events[-1]
    assert isinstance(done, HarnessDone)
    assert done.result.text == "巴黎。是法国首都。"
    assert done.result.failed is False


def test_settings_accept_global_tavily_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    monkeypatch.delenv("TIMEPET_SEARCH_API_KEY", raising=False)
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-env")
    assert Settings().search_api_key == "tvly-env"


def test_settings_accept_city_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    monkeypatch.delenv("TIMEPET_LOCATION_CITY", raising=False)
    monkeypatch.setenv("TIMEPET_CITY", "杭州")
    assert Settings().location_city == "杭州"


def test_tavily_search_posts_expected_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> object:
            return {
                "results": [
                    {"title": "巴黎", "url": "https://www.gov.cn/paris", "content": "法国首都"}
                ]
            }

    class FakeAsyncClient:
        def __init__(self, **kwargs: object) -> None:
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, **kwargs: object) -> FakeResponse:
            captured.update({"url": url, **kwargs})
            return FakeResponse()

    monkeypatch.setattr(providers.httpx, "AsyncClient", FakeAsyncClient)
    provider = providers.TavilySearchProvider(
        "https://api.tavily.com/search/", api_key="tvly-test"
    )

    results = asyncio.run(provider.search("法国首都"))

    assert results == [
        {"title": "巴黎", "url": "https://www.gov.cn/paris", "snippet": "法国首都"}
    ]
    assert captured["url"] == "https://api.tavily.com/search"
    assert captured["headers"] == {  # type: ignore[index]
        "Authorization": "Bearer tvly-test",
        "Content-Type": "application/json",
    }
    assert captured["json"] == {  # type: ignore[index]
        "query": "法国首都",
        "search_depth": "basic",
        "include_answer": False,
        "max_results": 5,
    }


def test_build_search_provider_defaults_to_tavily(
    monkeypatch: pytest.MonkeyPatch, db_session: object
) -> None:
    monkeypatch.setattr(providers.settings, "search_api_key", "tvly-test")
    provider = providers.build_search_provider(db_session)  # type: ignore[arg-type]
    assert isinstance(provider, providers.TavilySearchProvider)

    monkeypatch.setattr(providers.settings, "search_api_key", "")
    with pytest.raises(providers.UnavailableError):
        providers.build_search_provider(db_session)  # type: ignore[arg-type]


def test_safe_results_allows_any_domain_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.harness.search.settings.search_domain_blacklist", "")
    safe = search_module._safe_results(
        [{"title": "国外新闻", "url": "https://example.com/news", "snippet": "新闻"}]
    )
    assert len(safe) == 1


def test_safe_results_logs_filter_reasons(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    caplog.set_level(logging.INFO, logger="app.harness.search")
    monkeypatch.setattr(
        "app.harness.search.settings.search_domain_blacklist", "example.com"
    )
    results = [
        {"title": "天气", "url": "https://www.gov.cn/weather", "snippet": "晴"},
        {"title": "国外新闻", "url": "https://example.com/news", "snippet": "新闻"},
        {"title": "打架", "url": "https://www.edu.cn/a", "snippet": "内容"},
        {"title": "笨蛋", "url": "https://www.kepu.cn/b", "snippet": "内容"},
    ]

    safe = search_module._safe_results(results)

    assert len(safe) == 2
    assert (
        "search filter summary total=4 allowed=2 blacklist_blocked=1 "
        "invalid_blocked=0 safety_blocked=1" in caplog.text
    )
    assert "blacklist host=example.com url=https://example.com/news" in caplog.text
    assert "safety field=title url=https://www.edu.cn/a" in caplog.text
    assert "search filter kept: title=天气 url=https://www.gov.cn/weather snippet=晴" in caplog.text


def test_prompt_uses_wake_word_identity() -> None:
    from app.harness.prompts import build_prompt

    assert "你是儿童伙伴小卡" in build_prompt("chat", "你好", wake_word="小卡")
    assert "你是儿童伙伴TimePet" in build_prompt("chat", "你好")


def test_harness_prompt_uses_user_wake_word(db_session: object) -> None:
    from app.services.users import create_user

    user = create_user(db_session, name="小卡", wake_word="皮皮鲁")  # type: ignore[arg-type]
    llm = CapturingLLM()
    providers.set_llm_override(llm)
    try:
        asyncio.run(
            run_harness(
                db_session,  # type: ignore[arg-type]
                user_id=user.id,
                session_id=None,
                capability="chat",
                text="你好",
            )
        )
    finally:
        providers.set_llm_override(None)

    assert llm.prompts and "你是儿童伙伴皮皮鲁" in llm.prompts[0]
