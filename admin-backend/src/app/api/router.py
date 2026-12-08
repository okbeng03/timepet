"""管理端 REST 路由骨架（/admin/api）。"""

from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api import (
    conversations,
    data,
    data_ops,
    llm_eval,
    llm_records,
    prompts,
    providers,
    ui_admin,
    users,
)
from app.api.auth import router as auth_router
from app.api.sync import sync_status
from app.core.response import ok
from app.models.db import get_db
from app.security.auth import require_admin

admin_router = APIRouter(prefix="/admin/api")
admin_router.include_router(auth_router)
for module in (
    users,
    data,
    data_ops,
    llm_records,
    conversations,
    llm_eval,
    prompts,
    providers,
    ui_admin,
):
    admin_router.include_router(module.router)
admin_router.include_router(providers.routes_router)


@admin_router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@admin_router.get("/sync/status")
def read_sync_status(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """管理端同步状态页数据源。"""

    return ok(sync_status(db))


@admin_router.post("/sync/notify", status_code=204)
def notify(_claims: dict[str, Any] = Depends(require_admin)) -> Response:
    """可选增强：配置写操作后的即时推送占位（设备默认 60s 轮询）。"""

    return Response(status_code=204)
