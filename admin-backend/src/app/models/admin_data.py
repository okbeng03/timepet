"""管理端专属模型：评估、标注、提示词与唤醒判定配置。

设备业务表已统一定义在 shared/timepet_device_domain，不再在 admin 建镜像。
"""

from sqlalchemy import JSON, Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import AuditMixin, Base, new_uuid


class ManagedWakeConfig(AuditMixin, Base):
    """唤醒失败定性排查配置；单例 default。"""

    __tablename__ = "admin_wake_config"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default="default")
    similarity_threshold: Mapped[float] = mapped_column(Float, default=0.7, nullable=False)
    classification_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LlmEvaluation(AuditMixin, Base):
    """LLM 调用的人工评估/标注；关联设备原始记录。"""

    __tablename__ = "admin_llm_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    record_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    label: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    evaluation: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)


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
    report: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)


class PromptVersion(AuditMixin, Base):
    __tablename__ = "admin_prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    scope: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(String(4000), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
