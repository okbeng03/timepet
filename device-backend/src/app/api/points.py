"""积分查询端点（FR-016）。"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.response import ok
from app.models.db import get_db
from app.services.points import get_points_summary

router = APIRouter()


@router.get("/points")
def read_points(
    user_id: str = Query(...), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return ok(get_points_summary(db, user_id=user_id))
