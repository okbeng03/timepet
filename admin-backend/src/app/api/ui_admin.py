"""界面配置端点：直接维护共享 UiSchema / Theme / ComponentRegistration。"""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.db import get_db
from app.security.auth import require_admin
from app.services.versioning import bump_version
from timepet_core.context import actor_scope
from timepet_core.events import enqueue_event
from timepet_device_domain.ui import ComponentRegistration, Theme, UiSchema

router = APIRouter(prefix="/ui", tags=["ui"])

COMBINATIONS = {(mode, layout) for mode in ("normal", "focus") for layout in ("single", "dual")}


class SchemaUpdate(BaseModel):
    definition: dict[str, Any]


class ThemeCreate(BaseModel):
    name: str
    tokens: dict[str, Any]


class ComponentCreate(BaseModel):
    key: str
    level: int = 1
    name: str
    path: str
    panels: list[str] = []


def validate_definition(definition: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    layouts = definition.get("layouts", [])
    if {(item.get("mode"), item.get("layout")) for item in layouts} != COMBINATIONS:
        errors.append("四种 mode×layout 组合必须齐全")
    viewport = definition.get("viewport", {})
    if viewport.get("width") != 800 or viewport.get("height") != 480:
        errors.append("viewport 必须为 800×480")
    for layout in layouts:
        panels = layout.get("panels", {})
        if tuple(panels) != ("header", "body", "footer"):
            errors.append(f"{layout.get('mode')}/{layout.get('layout')}: panel 不合法")
        names = [
            str(instance.get("component", ""))
            for panel in panels.values()
            for instance in panel.get("children", [])
        ]
        if names.count("date") > 1 or names.count("time") > 1:
            errors.append("date/time 各至多一个")
    if definition.get("background", {}).get("type") not in {"color", "image", "component"}:
        errors.append("background 类型非法")
    return errors


def _active(db: Session) -> UiSchema | None:
    return db.scalar(select(UiSchema).where(UiSchema.active.is_(True)))


@router.get("/schema")
def read_schema(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    schema = _active(db)
    if schema is None:
        return ok({"version": 0, "definition": None})
    return ok({"version": schema.version, "definition": schema.definition})


@router.post("/schema/validate")
def validate_schema(
    definition: dict[str, Any],
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    errors = validate_definition(definition)
    return ok({"valid": not errors, "errors": errors})


@router.put("/schema")
def publish_schema(
    request: SchemaUpdate,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    errors = validate_definition(request.definition)
    if errors:
        from app.core.errors import ConflictError

        raise ConflictError("界面配置校验未通过：" + "；".join(errors))
    actor = f"admin:{claims.get('sub', 'unknown')}"
    with actor_scope(actor):
        current = _active(db)
        version = (int(current.version) + 1) if current is not None else 1
        if current is not None:
            current.active = False
        schema = UiSchema(
            version=version,
            name="default",
            definition=request.definition,
            active=True,
            origin="admin",
            parent_version=current.version if current is not None else None,
            created_by=actor,
            modified_by=actor,
        )
        db.add(schema)
        db.flush()
        enqueue_event(db, event_type="schema_changed", payload={"version": version})
        db.commit()
        bump_version(db)
        db.refresh(schema)
    return ok({"version": version, "definition": schema.definition})


@router.get("/themes")
def list_themes(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(Theme)).scalars())
    return ok([{"id": item.id, "name": item.name, "version": item.version} for item in items])


@router.post("/themes")
def create_theme(
    request: ThemeCreate,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = f"admin:{claims.get('sub', 'unknown')}"
    with actor_scope(actor):
        theme = db.scalar(select(Theme).where(Theme.name == request.name))
        if theme is None:
            theme = Theme(
                name=request.name,
                tokens=request.tokens,
                version=1,
                created_by=actor,
                modified_by=actor,
            )
            db.add(theme)
        else:
            theme.tokens = request.tokens
            theme.version += 1
        enqueue_event(
            db,
            event_type="theme_changed",
            payload={"name": theme.name, "version": theme.version},
        )
        db.commit()
        bump_version(db)
        db.refresh(theme)
    return ok({"id": theme.id, "name": theme.name, "version": theme.version})


@router.get("/components")
def list_components(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    items = list(db.execute(select(ComponentRegistration)).scalars())
    return ok(
        [
            {
                "id": item.id,
                "key": item.key,
                "level": item.level,
                "name": item.name,
                "path": item.path,
                "panels": item.panels,
                "enabled": item.enabled,
            }
            for item in items
        ]
    )


@router.post("/components")
def create_component(
    request: ComponentCreate,
    db: Session = Depends(get_db),
    claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    actor = f"admin:{claims.get('sub', 'unknown')}"
    with actor_scope(actor):
        item = db.scalar(
            select(ComponentRegistration).where(
                ComponentRegistration.key == request.key,
                ComponentRegistration.level == request.level,
            )
        )
        if item is None:
            item = ComponentRegistration(
                key=request.key,
                level=request.level,
                name=request.name,
                label=request.name,
                points=0,
                path=request.path,
                panels=request.panels,
                created_by=actor,
                modified_by=actor,
            )
            db.add(item)
        else:
            item.name = request.name
            item.path = request.path
            item.panels = request.panels
        enqueue_event(db, event_type="schema_changed", payload={"component": item.key})
        db.commit()
        bump_version(db)
        db.refresh(item)
    return ok({"id": item.id, "key": item.key, "level": item.level, "name": item.name})
