"""设备端 UI 配置镜像（FR-018/FR-022/FR-038）：schema / 主题 / 组件注册。"""

from typing import Any

from sqlalchemy import JSON, Boolean, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from timepet_core.database import AuditMixin, Base, new_uuid

ORIGIN_ADMIN = "admin"
ORIGIN_DEVICE_UPGRADE = "device_upgrade"


class UiSchema(AuditMixin, Base):
    """界面 schema 版本；同一时刻全库仅一个 active（服务层保证）。"""

    __tablename__ = "ui_schemas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    origin: Mapped[str] = mapped_column(String(24), default=ORIGIN_ADMIN, nullable=False)
    parent_version: Mapped[int | None] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)


class Theme(AuditMixin, Base):
    """主题令牌集合；生效主题由 schema 的 themes 引用决定，无 active 字段。"""

    __tablename__ = "themes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    tokens: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ComponentRegistration(AuditMixin, Base):
    """构建期组件注册项；path 仅为引用键，不做运行时加载。"""

    __tablename__ = "component_registrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    path: Mapped[str] = mapped_column(String(128), nullable=False)
    panels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (UniqueConstraint("key", "level"),)
