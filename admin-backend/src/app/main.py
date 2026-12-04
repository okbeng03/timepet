"""管理端 FastAPI 应用入口。"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import admin_router
from app.api.sync import router as sync_router
from app.core.config import settings
from app.core.errors import AppError, app_error_handler, unexpected_error_handler
from app.core.logging import setup_logging
from app.core.seed import seed_admin
from app.core.seed_safety_cases import seed_safety_cases
from app.models.db import SessionLocal, init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    setup_logging(settings.log_level)
    init_db()
    with SessionLocal() as db:
        seed_admin(db)
        seed_safety_cases(db)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(Exception, unexpected_error_handler)
app.include_router(admin_router)
app.include_router(sync_router)
