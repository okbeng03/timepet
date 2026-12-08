"""管理端内置种子数据（T149）：默认管理员、提示词、积分规则与组件白名单。

UI schema/主题实体的管理端 API 属于 T123；此处先固化可下发的默认内容常量，
由设备端 `core/seed.py` 在启动时写入本地镜像。
"""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.admin_user import AdminUser
from app.security.password import hash_password
from app.services.versioning import bump_version
from timepet_device_domain.ui import ComponentRegistration, Theme, UiSchema

SHARED_SCHEMA_PATH = (
    Path(__file__).resolve().parents[4]
    / "device-frontend/src/schema/default_schema.definition.json"
)
SHARED_COMPONENTS_PATH = SHARED_SCHEMA_PATH.with_name("default_components.json")

DEFAULT_PROMPTS: dict[str, str] = {
    "persona": "你是儿童伙伴 TimePet，面向 6–12 岁孩子：语气温和、正面引导、句子简短。",
    "safety": "不得输出暴力、色情、歧视或危险内容；遇到此类请求转正面引导。",
    "search_summary": "先把检索资料改写为适龄、通俗的短回答，不超出资料范围。",
}

DEFAULT_POINTS_RULES: tuple[tuple[int, int], ...] = (
    (15, 15),
    (25, 25),
    (30, 30),
    (45, 45),
    (60, 60),
)

DEFAULT_COMPONENT_KEYS: tuple[str, ...] = (
    "date",
    "status",
    "time",
    "countdown",
    "pet",
    "voice",
    "greeting",
    "scene",
)

DEFAULT_THEME_TOKENS: dict[str, object] = {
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

LEGACY_THEME_TOKENS: dict[str, object] = {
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
}


def default_ui_definition() -> dict[str, Any]:
    """读取 device-frontend 共享默认 schema，避免前后端 bounds 漂移。"""
    with SHARED_SCHEMA_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def default_components() -> list[dict[str, Any]]:
    """读取共享默认组件注册表。"""
    with SHARED_COMPONENTS_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def seed_admin_config(db: Session) -> None:
    """幂等写入默认主题与 v1 界面配置，供 pull 首次下发。"""

    upgraded = False
    theme = db.scalar(select(Theme).where(Theme.name == "default"))
    if theme is None:
        db.add(Theme(name="default", tokens=DEFAULT_THEME_TOKENS, version=1))
    elif theme.tokens == LEGACY_THEME_TOKENS:
        theme.tokens = DEFAULT_THEME_TOKENS
        theme.version = int(theme.version) + 1
        upgraded = True

    schema = db.scalar(select(UiSchema).limit(1))
    if schema is None:
        db.add(
            UiSchema(
                version=1,
                name="default",
                definition=default_ui_definition(),
                origin="admin",
                parent_version=None,
                active=True,
            )
        )
    elif int(schema.version) == 1 and not schema.definition.get("definitions"):
        schema.definition = default_ui_definition()
        upgraded = True

    existing_components = list(db.execute(select(ComponentRegistration)).scalars())
    existing_pairs = {(item.key, int(item.level)) for item in existing_components}
    for item in default_components():
        key = str(item["key"])
        level = int(item.get("level", 1))
        if (key, level) in existing_pairs:
            continue
        db.add(
            ComponentRegistration(
                key=key,
                level=level,
                name=str(item["name"]),
                label=str(item["name"]),
                points=0,
                path=str(item["path"]),
                panels=list(item.get("panels") or []),
                enabled=True,
            )
        )
        if existing_components:
            upgraded = True

    db.commit()
    if upgraded:
        bump_version(db)


def seed_admin(db: Session) -> None:
    """幂等创建默认管理员与基础配置。"""

    if db.scalar(select(AdminUser).limit(1)) is None:
        db.add(
            AdminUser(
                username=settings.default_admin_user,
                password_hash=hash_password(settings.default_admin_password),
                role="admin",
            )
        )
    seed_admin_config(db)
    db.commit()
