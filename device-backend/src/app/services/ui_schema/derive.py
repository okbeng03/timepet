"""升级派生 UI schema（FR-015）：复制激活版本、替换 pet 实例 id、旧版失活。

版本链以进程内寄存器保持派生语义，同时由积分服务持久化到 UiSchema 镜像表并入队上行。
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Any

from app.core.seed import default_definition
from app.services.level import pet_component_for_level

BASE_DEFINITION: dict[str, Any] = default_definition()


@dataclass(frozen=True)
class DerivedSchema:
    """一个 schema 版本；`origin=device_upgrade` 表示积分升级派生。"""

    version: int
    parent_version: int | None
    origin: str
    active: bool
    definition: dict[str, Any]
    pet_component: str
    user_key: str | None = None


def _is_users_pet(instance: dict[str, Any], user_key: str) -> bool:
    return (
        str(instance.get("component", "")).startswith("pet")
        and instance.get("user") == user_key
    )


def pet_instance_ids(definition: dict[str, Any], user_key: str) -> tuple[str, ...]:
    """列出某用户在所有组合中的 pet 实例 id（顺序稳定）。"""

    ids: list[str] = []
    for layout in definition.get("layouts", []):
        for panel in layout.get("panels", {}).values():
            for instance in panel.get("children", []):
                if _is_users_pet(instance, user_key):
                    ids.append(str(instance["id"]))
    return tuple(ids)


BASE_PET_IDS: dict[str, tuple[str, ...]] = {
    key: pet_instance_ids(BASE_DEFINITION, key) for key in ("user1", "user2")
}


def derive_definition(
    definition: dict[str, Any], *, user_key: str, level: int
) -> dict[str, Any]:
    """复制 schema 并把该用户的 pet 实例换成新等级组件 id。"""

    result = deepcopy(definition)
    component = pet_component_for_level(level)
    for layout in result.get("layouts", []):
        for panel in layout.get("panels", {}).values():
            for instance in panel.get("children", []):
                if _is_users_pet(instance, user_key):
                    instance["component"] = component
                    instance["id"] = f"{instance['id']}-L{level}"
    return result


class SchemaVersionRegistry:
    """进程内版本链：仅最新版本 active，派生时旧版自动失活。"""

    def __init__(self, base_definition: dict[str, Any] | None = None) -> None:
        self.base = deepcopy(base_definition or BASE_DEFINITION)
        self.versions: list[DerivedSchema] = []
        self._active = DerivedSchema(
            version=1,
            parent_version=None,
            origin="admin",
            active=True,
            definition=deepcopy(self.base),
            pet_component="pet",
        )

    def active_schema(self) -> DerivedSchema:
        return self._active

    def derive(self, *, user_key: str, level: int) -> DerivedSchema:
        previous = self._active
        component = pet_component_for_level(level)
        derived = DerivedSchema(
            version=previous.version + 1,
            parent_version=previous.version,
            origin="device_upgrade",
            active=True,
            definition=derive_definition(previous.definition, user_key=user_key, level=level),
            pet_component=component,
            user_key=user_key,
        )
        self.versions.extend([replace(previous, active=False), derived])
        self._active = derived
        return derived

    def adopt(self, derived: DerivedSchema) -> DerivedSchema:
        """采用从数据库版本链恢复出的 schema，避免进程内版本落后。"""
        self.versions.append(derived)
        self._active = derived
        return derived


_registry = SchemaVersionRegistry()


def reset_registry() -> None:
    """测试夹具：回到初始版本链。"""

    global _registry
    _registry = SchemaVersionRegistry()


def active_schema() -> DerivedSchema:
    return _registry.active_schema()


def derive_for_user(*, user_key: str, level: int) -> DerivedSchema:
    return _registry.derive(user_key=user_key, level=level)


def adopt_schema(derived: DerivedSchema) -> DerivedSchema:
    return _registry.adopt(derived)
