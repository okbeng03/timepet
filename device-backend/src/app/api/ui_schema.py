"""UI schema/主题下发与占位错误上报（FR-018/FR-022，US5）。"""

import logging
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.db import get_db
from app.ui_schema.loader import load_bundle

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/ui-schema")
def read_ui_schema(db: Session = Depends(get_db)) -> dict[str, Any]:
    """返回激活 schema、生效主题与注册项；校验错误只记录，不暴露给儿童。"""

    return ok(load_bundle(db))


class ComponentErrorRequest(BaseModel):
    """前端未注册组件/加载失败的占位上报。"""

    component: str
    message: str = ""


@router.post("/ui-schema/errors")
def report_component_error(
    request: ComponentErrorRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    """记录占位错误供管理端排查；不返回原始异常细节。"""

    logger.error("ui component unavailable: %s (%s)", request.component, request.message)
    return ok({"recorded": True})
