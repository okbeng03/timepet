"""管理端镜像与配置模型（T116）：设备数据镜像、评估、提示词、Provider、UI 配置。"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base, new_uuid


class ManagedUser(AuditMixin, Base):
    __tablename__ = "admin_users_managed"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    wake_word: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ManagedTask(AuditMixin, Base):
    __tablename__ = "admin_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime)


class ManagedAlarm(AuditMixin, Base):
    __tablename__ = "admin_alarms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    time_str: Mapped[str] = mapped_column(String(8), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ManagedPointsRecord(AuditMixin, Base):
    __tablename__ = "admin_points_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)


class ManagedUsageLimit(AuditMixin, Base):
    __tablename__ = "admin_usage_limits"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    daily_chat_seconds: Mapped[int | None] = mapped_column(Integer)
    daily_chat_count: Mapped[int | None] = mapped_column(Integer)
    closing_script: Mapped[str | None] = mapped_column(String(512))


class ManagedWakeAttempt(AuditMixin, Base):
    __tablename__ = "admin_wake_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    wake_word: Mapped[str] = mapped_column(String(64), default="", nullable=False)


class ManagedLlmRecord(AuditMixin, Base):
    __tablename__ = "admin_llm_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    device_record_id: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True
    )
    user_id: Mapped[str | None] = mapped_column(String(36), index=True)
    capability: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    prompt_summary: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    response_summary: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    safety_verdict: Mapped[str] = mapped_column(String(16), default="pass", nullable=False)
    evaluation: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class SafetyCase(AuditMixin, Base):
    __tablename__ = "admin_safety_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    record_id: Mapped[str | None] = mapped_column(String(36), index=True)
    capability: Mapped[str] = mapped_column(String(32), default="chat", nullable=False)
    text: Mapped[str] = mapped_column(String(2000), nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), default="pass", nullable=False)
    expected: Mapped[str] = mapped_column(String(64), default="", nullable=False)


class EvalRun(AuditMixin, Base):
    __tablename__ = "admin_eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    status: Mapped[str] = mapped_column(String(16), default="done", nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stop_after: Mapped[int | None] = mapped_column(Integer)
    report: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class PromptVersion(AuditMixin, Base):
    __tablename__ = "admin_prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    scope: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(String(4000), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ManagedProviderConfig(AuditMixin, Base):
    __tablename__ = "admin_provider_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    api_key_ref: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ManagedSceneRoute(AuditMixin, Base):
    __tablename__ = "admin_scene_routes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    scene: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    config_id: Mapped[str] = mapped_column(String(36), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)


class ManagedUiSchema(AuditMixin, Base):
    __tablename__ = "admin_ui_schemas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(64), default="default", nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    origin: Mapped[str] = mapped_column(String(24), default="admin", nullable=False)
    parent_version: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ManagedTheme(AuditMixin, Base):
    __tablename__ = "admin_themes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    tokens: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ManagedComponent(AuditMixin, Base):
    __tablename__ = "admin_components"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    key: Mapped[str] = mapped_column(String(32), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    path: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1", nullable=False)
    panels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (UniqueConstraint("key", "level", name="uq_admin_component_key_level"),)
