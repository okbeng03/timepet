"""ProviderConfig / SceneModelRoute（FR-036）：云端能力可配置、按场景分模型。"""

from typing import Any

from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

KIND_LLM = "llm"
KIND_SEARCH = "search"

SCENE_CHAT = "chat"
SCENE_QA = "qa"
SCENE_SEARCH_SUMMARY = "search_summary"
SCENE_TASK_SPLIT = "task_split"
SCENE_INTENT = "intent"
SCENES = (SCENE_CHAT, SCENE_QA, SCENE_SEARCH_SUMMARY, SCENE_TASK_SPLIT, SCENE_INTENT)


class ProviderConfig(AuditMixin, Base):
    """云端服务配置；api_key_ref 为加密引用，不明文落库或写日志。"""

    __tablename__ = "provider_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str | None] = mapped_column(String(512))
    api_key_ref: Mapped[str | None] = mapped_column(String(512))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SceneModelRoute(AuditMixin, Base):
    """场景 → Provider/模型绑定；每场景唯一。"""

    __tablename__ = "scene_model_routes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    scene: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    config_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
