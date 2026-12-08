"""配置变更广播：schema/theme 变更后通知设备前端。"""

from app.services.realtime import publish


async def notify_schema_changed(version: int) -> None:
    await publish("schema_changed", {"version": version})


async def notify_theme_changed(version: int) -> None:
    await publish("theme_changed", {"version": version})
