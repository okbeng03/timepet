"""LLM/Search Provider 抽象（FR-026/FR-036/FR-037）：可配置、超时即失败、离线回退提示。"""

from collections.abc import AsyncIterator
from typing import Any, Protocol

import httpx
from openai import AsyncOpenAI
from sqlalchemy.orm import Session

from app.core.config import settings
from app.harness.routing import default_provider, resolve_route
from app.models.provider import KIND_LLM, KIND_SEARCH, ProviderConfig


class UnavailableError(RuntimeError):
    """云端不可用（未配置、失败或超时）；调用方 MUST 给出儿童可读提示。"""


class LLMProvider(Protocol):
    """文本生成能力；`stream` 逐 token 输出，`complete` 返回完整文本。"""

    async def complete(self, prompt: str, **kwargs: Any) -> str: ...

    def stream(self, prompt: str, **kwargs: Any) -> AsyncIterator[str]: ...


class SearchProvider(Protocol):
    """检索能力；每条结果含 title/url/snippet。"""

    async def search(self, query: str, **kwargs: Any) -> list[dict[str, str]]: ...


_llm_override: LLMProvider | None = None
_search_override: SearchProvider | None = None


def set_llm_override(provider: LLMProvider | None) -> None:
    """测试替身注入；生产路径不调用。"""

    global _llm_override
    _llm_override = provider


def set_search_override(provider: SearchProvider | None) -> None:
    global _search_override
    _search_override = provider


class OpenAILLMProvider:
    """OpenAI SDK Chat Completions 客户端（兼容百炼 OpenAI 模式）。"""

    # TODO:: 有点粗糙，直接丢了 system prompt；不考虑多轮对话；不支持流式
    # 在 device-backend/src/app/harness/prompts.py 中，有对 prompt 的处理；但是是不是太简单了

    def __init__(
        self, base_url: str, model: str, *, api_key: str | None = None, timeout: float | None = None
    ) -> None:
        key = api_key or settings.llm_api_key
        if not key:
            raise UnavailableError("尚未配置云端 AI")
        self.model = model
        self.timeout = settings.llm_timeout_seconds if timeout is None else timeout
        self._client = AsyncOpenAI(
            base_url=base_url.rstrip("/"),
            api_key=key,
            timeout=self.timeout,
            max_retries=0,
        )

    async def complete(self, prompt: str, **kwargs: Any) -> str:
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                **kwargs,
            )
            return response.choices[0].message.content or ""
        except Exception as exc:  # noqa: BLE001 - 统一转换为可提示的失败
            raise UnavailableError("云端 AI 暂时不可用") from exc

    async def stream(self, prompt: str, **kwargs: Any) -> AsyncIterator[str]:
        """逐 token 返回增量；失败同样转换为可播报的 UnavailableError。"""

        kwargs.pop("stream", None)
        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
                **kwargs,
            )
            async for chunk in response:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except Exception as exc:  # noqa: BLE001
            raise UnavailableError("云端 AI 暂时不可用") from exc


class HttpSearchProvider:
    """HTTP 检索客户端；具体供应商由 base_url 决定。"""

    def __init__(self, base_url: str, *, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def search(self, query: str, **kwargs: Any) -> list[dict[str, str]]:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
                response = await client.get(
                    self.base_url, headers=headers, params={"q": query, **kwargs}
                )
                response.raise_for_status()
                payload = response.json()
                return [
                    {
                        "title": str(item.get("title", "")),
                        "url": str(item.get("url", "")),
                        "snippet": str(item.get("snippet", "")),
                    }
                    for item in payload.get("results", [])
                ]
        except Exception as exc:  # noqa: BLE001
            raise UnavailableError("检索暂时不可用") from exc


class TavilySearchProvider:
    """Tavily Search API：Bearer 鉴权，结果 content 映射为 snippet。"""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        api_key: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.base_url = (base_url or settings.search_base_url).rstrip("/")
        self.api_key = api_key or settings.search_api_key
        self.timeout = settings.llm_timeout_seconds if timeout is None else timeout

    async def search(self, query: str, **kwargs: Any) -> list[dict[str, str]]:
        if not self.api_key:
            raise UnavailableError("尚未配置联网检索")
        payload: dict[str, Any] = {
            "query": query,
            "search_depth": kwargs.pop("search_depth", settings.search_depth),
            "include_answer": False,
            "max_results": min(int(kwargs.pop("max_results", settings.search_max_results)), 20),
            **kwargs,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.base_url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
            return [
                {
                    "title": str(item.get("title", "")),
                    "url": str(item.get("url", "")),
                    "snippet": str(item.get("content") or item.get("snippet") or ""),
                }
                for item in data.get("results", [])
            ]
        except Exception as exc:  # noqa: BLE001
            raise UnavailableError("检索暂时不可用") from exc


def build_llm_provider(db: Session, scene: str) -> LLMProvider:
    """按场景解析 Provider；未配置时按失败处理（不静默）。"""

    if _llm_override is not None:
        return _llm_override
    route = resolve_route(db, scene)
    config = (
        default_provider(db, KIND_LLM)
        if route is None
        else db.get(ProviderConfig, route.config_id)
    )
    base_url = settings.llm_base_url
    model = route.model if route is not None else settings.llm_model
    api_key = settings.llm_api_key
    if config is not None:
        base_url = config.base_url or base_url
        api_key = config.api_key_ref or api_key
    return OpenAILLMProvider(base_url, model, api_key=api_key)


def build_search_provider(db: Session) -> SearchProvider:
    if _search_override is not None:
        return _search_override
    config = default_provider(db, KIND_SEARCH)
    base_url = settings.search_base_url
    api_key = settings.search_api_key
    provider_name = ""
    if config is not None:
        base_url = config.base_url or base_url
        api_key = config.api_key_ref or api_key
        provider_name = (config.provider or "").lower()
    if not api_key:
        raise UnavailableError("尚未配置联网检索")
    if "tavily" in provider_name or "tavily" in base_url.lower():
        return TavilySearchProvider(base_url, api_key=api_key)
    return HttpSearchProvider(base_url, api_key=api_key)
