"""UI schema 加载与校验（FR-018/FR-022/FR-038）：四组合、panel 白名单、path 映射。"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ui import ComponentRegistration, Theme, UiSchema

logger = logging.getLogger(__name__)

COMBINATIONS = frozenset(
    (mode, layout) for mode in ("normal", "focus") for layout in ("single", "dual")
)
PANEL_NAMES = ("header", "body", "footer")


def bounds_overlap(a: list[int], b: list[int]) -> bool:
    return not (
        a[0] + a[2] <= b[0]
        or b[0] + b[2] <= a[0]
        or a[1] + a[3] <= b[1]
        or b[1] + b[3] <= a[1]
    )


def validate_definition(
    definition: dict[str, Any], components: list[ComponentRegistration]
) -> list[str]:
    """返回校验错误列表；空列表表示可安全下发。"""

    errors: list[str] = []
    layouts = definition.get("layouts", [])
    combos = {(item.get("mode"), item.get("layout")) for item in layouts}
    if combos != set(COMBINATIONS):
        errors.append("四种 mode×layout 组合必须齐全")

    available = {item.name for item in components if item.enabled}
    panels_allowed = {
        item.name: set(item.panels) for item in components if item.enabled
    }
    viewport = definition.get("viewport", {})

    for layout in layouts:
        panels = layout.get("panels", {})
        label = f"{layout.get('mode')}/{layout.get('layout')}"
        if tuple(panels) != PANEL_NAMES:
            errors.append(f"{label}: panel 必须为 header/body/footer")
        boxes = [panel.get("bounds", []) for panel in panels.values()]
        for index, first in enumerate(boxes):
            for second in boxes[index + 1 :]:
                if len(first) == 4 and len(second) == 4 and bounds_overlap(first, second):
                    errors.append(f"{label}: panel 区域重叠")
        date_count = time_count = 0
        per_user: dict[str, dict[str, list[set[str]]]] = {}
        for panel_name, panel in panels.items():
            width, height = (panel.get("bounds") or [0, 0, 0, 0])[2:4]
            for instance in panel.get("children", []):
                name = str(instance.get("component", ""))
                if name not in available:
                    errors.append(f"{label}: 未注册组件 {name}")
                elif panel_name not in panels_allowed.get(name, set()):
                    errors.append(f"{label}: {name} 不允许放在 {panel_name}")
                bounds = instance.get("bounds", [])
                if len(bounds) != 4 or not (
                    bounds[0] >= 0 and bounds[1] >= 0
                    and bounds[0] + bounds[2] <= width
                    and bounds[1] + bounds[3] <= height
                ):
                    errors.append(f"{label}: 实例 {instance.get('id')} 越界")
                if name == "date":
                    date_count += 1
                if name == "time":
                    time_count += 1
                if name.startswith("pet") or name == "countdown":
                    user = str(instance.get("user", "global"))
                    bucket = "pet" if name.startswith("pet") else "countdown"
                    show = instance.get("show")
                    states = set(show) if isinstance(show, list) and show else {"normal", "focus"}
                    if not states <= {"normal", "focus"}:
                        errors.append(f"{label}: 实例 {instance.get('id')} 的 show 非法")
                    seen = per_user.setdefault(user, {}).setdefault(bucket, [])
                    if any(states & previous for previous in seen):
                        errors.append(f"{label}: {user} 的 {bucket} 在同一 userState 下重复")
                    seen.append(states)
                    if name.startswith("pet") and not instance.get("key"):
                        errors.append(f"{label}: pet 实例缺少 key")
                if name.startswith("pet") and instance.get("path") == "":
                    errors.append(f"{label}: pet path 映射为空")
        if date_count > 1 or time_count > 1:
            errors.append(f"{label}: date/time 各至多一个")
    background = definition.get("background", {})
    if background.get("type") not in {"color", "image", "component"}:
        errors.append("background 类型非法")
    if viewport.get("width") != 800 or viewport.get("height") != 480:
        errors.append("viewport 必须为 800×480")
    return errors


def active_schema(db: Session) -> UiSchema | None:
    return db.execute(
        select(UiSchema).where(UiSchema.active.is_(True)).limit(1)
    ).scalar_one_or_none()


def load_bundle(db: Session) -> dict[str, Any]:
    """读取激活版本、生效主题与注册项；配置异常记录错误并回退内置种子。"""

    from app.core.seed import seed_device

    schema = active_schema(db)
    if schema is None:
        seed_device(db)
        schema = active_schema(db)
    if schema is None:
        raise RuntimeError("没有可用的 UI schema")
    components = list(db.execute(select(ComponentRegistration)).scalars())
    errors = validate_definition(schema.definition, components)
    if errors:
        logger.error("ui schema validation failed version=%s: %s", schema.version, errors)
    theme_name = (schema.definition.get("themes") or ["default"])[0]
    theme = db.execute(select(Theme).where(Theme.name == theme_name)).scalar_one_or_none()
    if theme is None:
        logger.error("theme %s missing, fallback to default", theme_name)
        theme = db.execute(select(Theme).where(Theme.name == "default")).scalar_one_or_none()
    return {
        "schema": schema.definition,
        "theme": {
            "name": theme.name if theme else "default",
            "tokens": theme.tokens if theme else {},
        },
        "components": [
            {
                "id": item.id,
                "key": item.key,
                "name": item.name,
                "label": item.label,
                "level": item.level,
                "points": item.points,
                "path": item.path,
                "panels": item.panels,
                "version": item.version,
                "enabled": item.enabled,
            }
            for item in components
        ],
        "version": schema.version,
        "validation_errors": errors,
    }
