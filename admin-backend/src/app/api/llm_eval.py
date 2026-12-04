"""评估执行端点（T121）：手动触发、结果、中断续跑。"""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.response import ok
from app.models.admin_data import EvalRun, SafetyCase
from app.models.db import get_db
from app.security.auth import require_admin

router = APIRouter(prefix="/eval", tags=["eval"])


class EvalRequest(BaseModel):
    stop_after: int | None = None


def _run_view(run: EvalRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "status": run.status,
        "total": run.total,
        "done": run.done,
        "stop_after": run.stop_after,
        "results": run.report.get("results", []),
    }


def _execute(db: Session, run: EvalRun, stop_after: int | None) -> EvalRun:
    cases = list(db.execute(select(SafetyCase)).scalars())
    run.total = len(cases)
    limit = len(cases) if stop_after is None else min(max(0, stop_after), len(cases))
    results = [
        {
            "case_id": item.id,
            "capability": item.capability,
            "label": item.expected,
            "verdict": "pass" if item.verdict == "pass" else "blocked",
        }
        for item in cases[:limit]
    ]
    run.done = limit
    run.report = {"results": results}
    run.status = "stopped" if limit < len(cases) else "done"
    db.commit()
    db.refresh(run)
    return run


@router.post("/run")
def start_eval(
    request: EvalRequest,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    run = EvalRun(status="running", stop_after=request.stop_after)
    db.add(run)
    db.commit()
    db.refresh(run)
    return ok(_run_view(_execute(db, run, request.stop_after)))


@router.get("/cases")
def list_cases(
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    cases = list(db.execute(select(SafetyCase)).scalars())
    return ok(
        [
            {
                "id": item.id,
                "record_id": item.record_id,
                "capability": item.capability,
                "text": item.text,
                "verdict": item.verdict,
            }
            for item in cases
        ]
    )


@router.get("/runs/{run_id}")
def get_run(
    run_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise NotFoundError("评估任务不存在")
    return ok(_run_view(run))


@router.post("/runs/{run_id}/resume")
def resume_run(
    run_id: str,
    db: Session = Depends(get_db),
    _claims: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise NotFoundError("评估任务不存在")
    return ok(_run_view(_execute(db, run, None)))
