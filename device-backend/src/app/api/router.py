"""设备端 REST 路由注册（按阶段逐步填充）。"""

from fastapi import APIRouter

from app.api import alarms, chat, debug, points, pomodoro, state, tasks, ui_schema, users

api_router = APIRouter(prefix="/api")
api_router.include_router(state.router)
api_router.include_router(users.router)
api_router.include_router(tasks.router)
api_router.include_router(alarms.router)
api_router.include_router(pomodoro.router)
api_router.include_router(points.router)
api_router.include_router(chat.router)
api_router.include_router(ui_schema.router)
api_router.include_router(debug.router)
