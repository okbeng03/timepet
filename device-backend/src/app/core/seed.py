"""设备端内置种子数据（FR-039/FR-031）：默认主题、组件、schema、积分规则。"""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.points import PointsRule
from app.models.ui import ORIGIN_ADMIN, ComponentRegistration, Theme, UiSchema

SHARED_SCHEMA_PATH = (
    Path(__file__).resolve().parents[4]
    / "device-frontend/src/schema/default_schema.definition.json"
)
SHARED_COMPONENTS_PATH = SHARED_SCHEMA_PATH.with_name("default_components.json")
DEFAULT_THEME_NAME = "default"

DEFAULT_THEME_TOKENS: dict[str, Any] = {
    "colors": {
        "primary": "#3478E5",
        "secondary": "#62C9ED",
        "background": "#FFFDF7",
        "accent": "#FFC857",
        "success": "#65B96E",
        "warning": "#F28B62",
    },
    "font": {
        "family": "'PingFang SC', 'Noto Sans SC', system-ui, sans-serif",
        "size": 16,
        "weight": 500,
    },
    "spacing": {"xs": 4, "sm": 8, "md": 16, "lg": 24},
    "sizes": {"small": 16, "medium": 24, "large": 36},
    "countdown": {"blueAbove": 0.5, "greenAbove": 0.25, "yellowAbove": 0.1},
}

LEGACY_THEME_TOKENS: dict[str, Any] = {
    "colors": {
        "primary": "#2F6FED",
        "secondary": "#5B6B82",
        "background": "#F7F3EA",
        "accent": "#F7C948",
        "success": "#37B24D",
        "warning": "#F08C00",
    },
    "font": {"family": "sans-serif", "size": 24, "weight": 600},
    "spacing": {"xs": 2, "sm": 4, "md": 8, "lg": 16},
    "sizes": {"small": 16, "medium": 24, "large": 36},
    "countdown": {"blueAbove": 0.5, "greenAbove": 0.25, "yellowAbove": 0.1},
}

COMPONENT_SEEDS: tuple[dict[str, Any], ...] = tuple(
    json.loads(SHARED_COMPONENTS_PATH.read_text(encoding="utf-8"))
)

PANELS: dict[str, list[int]] = {
    "header": [0, 0, 800, 40],
    "body": [0, 40, 800, 400],
    "footer": [0, 440, 800, 40],
}


def _instance(
    instance_id: str,
    component: str,
    *,
    user: str | None = None,
    bounds: list[int],
    align: str = "left",
    vertical_align: str = "middle",
    key: str | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": instance_id,
        "component": component,
        "bounds": bounds,
        "align": align,
        "verticalAlign": vertical_align,
    }
    if user is not None:
        item["user"] = user
    if key is not None:
        item["key"] = key
    return item


def _layout(mode: str, layout: str) -> dict[str, Any]:
    header = [
        _instance("date", "date", bounds=[300, 4, 200, 32], align="center"),
        _instance("status-u1", "status", user="user1", bounds=[700, 4, 90, 32], align="right"),
    ]
    if layout == "single":
        if mode == "normal":
            body = [
                _instance("time", "time", bounds=[40, 60, 320, 280]),
                _instance("pet-u1", "pet", user="user1", bounds=[430, 80, 300, 280], key="pet"),
            ]
        else:
            body = [
                _instance("countdown-u1", "countdown", user="user1", bounds=[40, 80, 260, 260]),
                _instance("time", "time", bounds=[560, 20, 200, 80]),
                _instance("pet-u1", "pet", user="user1", bounds=[560, 180, 200, 200], key="pet"),
            ]
    else:
        header = [
            _instance("status-u2", "status", user="user2", bounds=[10, 4, 90, 32]),
            _instance("date", "date", bounds=[300, 4, 200, 32], align="center"),
            _instance("status-u1", "status", user="user1", bounds=[700, 4, 90, 32], align="right"),
        ]
        if mode == "normal":
            body = [
                _instance("pet-u2", "pet", user="user2", bounds=[20, 80, 220, 260], key="pet"),
                _instance("time", "time", bounds=[270, 80, 260, 260]),
                _instance("pet-u1", "pet", user="user1", bounds=[560, 80, 220, 260], key="pet"),
            ]
        else:
            body = [
                _instance("pet-u2", "pet", user="user2", bounds=[20, 90, 200, 240], key="pet"),
                _instance("time", "time", bounds=[260, 10, 280, 90]),
                _instance("countdown-u1", "countdown", user="user1", bounds=[280, 140, 220, 220]),
                _instance("pet-u1", "pet", user="user1", bounds=[570, 220, 200, 160], key="pet"),
            ]
    footer = [_instance("voice", "voice", bounds=[0, 0, 800, 40])]
    children_by_panel = (header, body, footer)
    return {
        "mode": mode,
        "layout": layout,
        "panels": {
            name: {"bounds": bounds, "children": children}
            for (name, bounds), children in zip(
                PANELS.items(), children_by_panel, strict=True
            )
        },
    }


def default_definition() -> dict[str, Any]:
    """读取 device-frontend 共享默认 schema，避免前后端 bounds 漂移。"""
    with SHARED_SCHEMA_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def seed_device(db: Session) -> None:
    """幂等写入内置配置；仅升级仍为旧默认值的主题与背景。"""

    default_theme = db.execute(
        select(Theme).where(Theme.name == DEFAULT_THEME_NAME)
    ).scalar_one_or_none()
    if default_theme is None:
        db.add(
            Theme(
                name=DEFAULT_THEME_NAME,
                tokens=DEFAULT_THEME_TOKENS,
                version=1,
            )
        )
    elif default_theme.tokens == LEGACY_THEME_TOKENS:
        default_theme.tokens = DEFAULT_THEME_TOKENS
        default_theme.version = int(default_theme.version) + 1
    for seed in COMPONENT_SEEDS:
        exists = db.execute(
            select(ComponentRegistration).where(
                ComponentRegistration.key == seed["key"],
                ComponentRegistration.level == seed.get("level", 1),
            )
        ).scalar_one_or_none()
        if exists is None:
            db.add(
                ComponentRegistration(
                    key=str(seed["key"]),
                    name=str(seed["name"]),
                    label=str(seed["label"]),
                    path=str(seed["path"]),
                    panels=list(seed["panels"]),
                    level=int(seed.get("level", 1)),
                    points=int(seed.get("points", 0)),
                    version="1",
                    enabled=True,
                )
            )
    active_schema = db.execute(
        select(UiSchema).where(UiSchema.active.is_(True))
    ).scalar_one_or_none()
    if active_schema is None:
        db.add(
            UiSchema(
                version=1,
                name=DEFAULT_THEME_NAME,
                definition=default_definition(),
                origin=ORIGIN_ADMIN,
                active=True,
            )
        )
    elif int(active_schema.version) == 1 and not active_schema.definition.get("definitions"):
        active_schema.definition = default_definition()
    for minutes in (15, 25, 30, 45, 60):
        if db.execute(
            select(PointsRule).where(PointsRule.duration_minutes == minutes)
        ).scalar_one_or_none() is None:
            db.add(PointsRule(duration_minutes=minutes, points=minutes, streak_bonus=0))
    db.commit()
