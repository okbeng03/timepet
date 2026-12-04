"""场景路由（FR-036/FR-041）：capability → scene → Provider/模型。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.llm_record import (
    CAPABILITY_CHAT,
    CAPABILITY_QA,
    CAPABILITY_SEARCH,
    CAPABILITY_TASK_SPLIT,
)
from app.models.provider import (
    SCENE_CHAT,
    SCENE_QA,
    SCENE_SEARCH_SUMMARY,
    SCENE_TASK_SPLIT,
    ProviderConfig,
    SceneModelRoute,
)

_CAPABILITY_SCENE = {
    CAPABILITY_CHAT: SCENE_CHAT,
    CAPABILITY_QA: SCENE_QA,
    CAPABILITY_SEARCH: SCENE_SEARCH_SUMMARY,
    CAPABILITY_TASK_SPLIT: SCENE_TASK_SPLIT,
}


def scene_for_capability(capability: str) -> str:
    """未知 capability 统一回退 chat 场景。"""

    return _CAPABILITY_SCENE.get(capability, SCENE_CHAT)


def resolve_route(db: Session, scene: str) -> SceneModelRoute | None:
    """取启用的场景绑定；管理端未配置时返回 None 走默认 Provider。"""

    route = db.execute(
        select(SceneModelRoute).where(SceneModelRoute.scene == scene).limit(1)
    ).scalar_one_or_none()
    if route is None:
        return None
    config = db.get(ProviderConfig, route.config_id)
    if config is None or not config.enabled:
        return None
    return route


def default_provider(db: Session, kind: str) -> ProviderConfig | None:
    """场景未绑定时回退到同类型的任一启用配置。"""

    return db.execute(
        select(ProviderConfig)
        .where(ProviderConfig.kind == kind, ProviderConfig.enabled.is_(True))
        .limit(1)
    ).scalar_one_or_none()


def route_unknown(text: str) -> str:
    """本地意图未命中时按关键词归类到云端 capability（FR-041）。"""

    if any(word in text for word in ("天气", "新闻", "查一下", "搜索", "资料")):
        return CAPABILITY_SEARCH
    if any(word in text for word in ("为什么", "怎么", "什么是", "多少", "谁")):
        return CAPABILITY_QA
    return CAPABILITY_CHAT
