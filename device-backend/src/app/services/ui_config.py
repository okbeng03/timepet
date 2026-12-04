"""配置变更广播与同步落地（FR-018/FR-022）：schema/theme 变更后通知设备前端。"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ui import ComponentRegistration, Theme, UiSchema
from app.models.user import User
from app.services.realtime import publish


async def notify_schema_changed(version: int) -> None:
    await publish("schema_changed", {"version": version})


async def notify_theme_changed(version: int) -> None:
    await publish("theme_changed", {"version": version})


def apply_pulled_config(db: Session, payload: dict[str, Any]) -> dict[str, int | None]:
    """把管理端下发配置写入设备镜像；返回变更版本号供 WS 通知。"""

    versions: dict[str, int | None] = {"schema": None, "theme": None}

    pulled_users = payload.get("users")
    if pulled_users is not None:
        active_ids = {
            str(item.get("id", ""))
            for item in pulled_users
            if isinstance(item, dict) and item.get("id")
        }
        for local in db.execute(select(User)).scalars():
            if local.id not in active_ids and local.active:
                local.active = False

        for item in pulled_users:
            if not isinstance(item, dict):
                continue
            user_id = str(item.get("id", ""))
            name = str(item.get("name", "")).strip()[:20]
            wake_word = str(item.get("wake_word", "")).strip()[:8]
            if not user_id or not name or not wake_word:
                continue
            conflict = db.execute(
                select(User).where(User.wake_word == wake_word, User.id != user_id)
            ).scalar_one_or_none()
            if conflict is not None:
                conflict.wake_word = f"_{conflict.id[:7]}"
            user = db.get(User, user_id)
            if user is None:
                db.add(User(id=user_id, name=name, wake_word=wake_word, active=True))
            else:
                user.name = name
                user.wake_word = wake_word
                user.active = True
        db.flush()

    ui = payload.get("ui") or {}

    theme_data = ui.get("theme")
    if theme_data:
        name = str(theme_data.get("name", "default"))
        tokens = dict(theme_data.get("tokens") or {})
        theme = db.execute(select(Theme).where(Theme.name == name)).scalar_one_or_none()
        incoming_version = int(theme_data.get("version") or 0)
        if theme is None:
            theme = Theme(name=name, tokens=tokens, version=incoming_version or 1)
            db.add(theme)
        else:
            theme.tokens = tokens
            if incoming_version > int(theme.version):
                theme.version = incoming_version
        versions["theme"] = theme.version

    for item in ui.get("components") or []:
        key = str(item.get("key", ""))
        level = int(item.get("level", 1))
        existing = db.execute(
            select(ComponentRegistration).where(
                ComponentRegistration.key == key, ComponentRegistration.level == level
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                ComponentRegistration(
                    key=key,
                    name=str(item.get("name", key)),
                    label=str(item.get("label", key)),
                    level=level,
                    points=int(item.get("points", 0)),
                    path=str(item.get("path", key)),
                    panels=list(item.get("panels") or []),
                    version=str(item.get("version", "1")),
                    enabled=bool(item.get("enabled", True)),
                )
            )
        else:
            existing.path = str(item.get("path", existing.path))
            existing.enabled = bool(item.get("enabled", existing.enabled))
            existing.panels = list(item.get("panels") or existing.panels)

    schema_payload = ui.get("schema")
    if schema_payload:
        version = int(schema_payload.get("version") or 0)
        if version <= 0:
            active = db.execute(
                select(UiSchema).where(UiSchema.active.is_(True)).limit(1)
            ).scalar_one_or_none()
            version = (int(active.version) + 1) if active is not None else 1

        definition = dict(schema_payload.get("definition") or {})
        existing = db.scalar(select(UiSchema).where(UiSchema.version == version))
        for previous in db.execute(select(UiSchema)).scalars():
            previous.active = False

        if existing is None:
            db.add(
                UiSchema(
                    version=version,
                    name=str(schema_payload.get("name", "remote")),
                    definition=definition,
                    origin=str(schema_payload.get("origin", "admin")),
                    parent_version=schema_payload.get("parent_version"),
                    active=True,
                )
            )
        else:
            existing.name = str(schema_payload.get("name", existing.name))
            existing.definition = definition
            existing.origin = str(schema_payload.get("origin", existing.origin))
            existing.parent_version = schema_payload.get("parent_version")
            existing.active = True
        versions["schema"] = version

    db.commit()
    return versions
