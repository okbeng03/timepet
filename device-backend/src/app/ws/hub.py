"""WS 连接管理器与广播 API。"""

import logging
from typing import Any

from fastapi import WebSocket

from app.ws.events import EventType, envelope

logger = logging.getLogger(__name__)


class ConnectionManager:
    """维护设备前端的 WS 连接集合，广播失败即断开。"""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)
        logger.info("ws connected total=%d", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)
        logger.info("ws disconnected total=%d", len(self._connections))

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    async def broadcast(
        self,
        event_type: EventType,
        payload: dict[str, Any],
        user_id: str | None = None,
    ) -> None:
        """向所有连接推送事件；payload 内含 user_id 以保证归属可判。"""

        event = envelope(event_type, payload, user_id)
        dead: list[WebSocket] = []
        for websocket in list(self._connections):
            try:
                await websocket.send_json(event)
            except Exception:  # noqa: BLE001 - 连接级失败一律剔除
                dead.append(websocket)
        for websocket in dead:
            self.disconnect(websocket)


hub = ConnectionManager()
