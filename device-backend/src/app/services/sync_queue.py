"""设备端同步引擎：出站队列、指数退避、死信与配置拉取（T126）。"""

import json
import logging
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import utcnow
from app.models.sync_queue import (
    STATE_DEAD,
    STATE_FAILED,
    STATE_PENDING,
    STATE_SENT,
    SyncQueueItem,
)

logger = logging.getLogger(__name__)

BACKOFF_BASE_SECONDS = 2
MAX_BACKOFF_SECONDS = 300
BATCH_LIMIT = 100


class SyncEngine:
    """上行推送与配置拉取；失败静默重试，不影响本地使用（CHK023）。"""

    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = (base_url or settings.admin_base_url).rstrip("/")
        self.token = token or settings.device_token
        self._client = client

    # ---------- 入队 ----------

    @staticmethod
    def enqueue(
        db: Session,
        entity_type: str,
        entity_id: str,
        payload: dict[str, Any],
        op: str = "upsert",
    ) -> SyncQueueItem:
        """写入一条待上行记录。"""

        item = SyncQueueItem(
            entity_type=entity_type,
            entity_id=entity_id,
            op=op,
            payload=json.dumps(payload, ensure_ascii=False),
            state=STATE_PENDING,
        )
        db.add(item)
        db.commit()
        return item

    @staticmethod
    def pending_count(db: Session) -> int:
        stmt = select(func.count()).select_from(SyncQueueItem).where(
            SyncQueueItem.state.in_([STATE_PENDING, STATE_FAILED])
        )
        return int(db.execute(stmt).scalar_one())

    # ---------- 上行 ----------

    async def push_pending(self, db: Session) -> tuple[int, int]:
        """推送一批待上行记录，返回 (accepted, rejected)。"""

        now = utcnow()
        stmt = (
            select(SyncQueueItem)
            .where(
                SyncQueueItem.state.in_([STATE_PENDING, STATE_FAILED]),
                (SyncQueueItem.next_attempt_at.is_(None)) | (SyncQueueItem.next_attempt_at <= now),
            )
            .order_by(SyncQueueItem.created_at)
            .limit(BATCH_LIMIT)
        )
        items = list(db.execute(stmt).scalars())
        if not items:
            return 0, 0

        payload = {
            "items": [
                {
                    "entity_type": item.entity_type,
                    "entity_id": item.entity_id,
                    "op": item.op,
                    "payload": json.loads(item.payload),
                    "updated_at": item.updated_at.isoformat(),
                }
                for item in items
            ]
        }

        try:
            response = await self._request("POST", "/sync/upsert", json=payload)
        except httpx.HTTPError as exc:
            self._mark_failed(db, items, f"network: {exc}")
            return 0, len(items)

        if response.status_code != 200:
            self._mark_failed(db, items, f"http {response.status_code}")
            return 0, len(items)

        body = response.json()
        accepted: set[str] = set(body.get("accepted", []))
        rejected: dict[str, str] = {
            entry["entity_id"]: entry.get("reason", "rejected")
            for entry in body.get("rejected", [])
        }

        accepted_count = 0
        for item in items:
            if item.entity_id in accepted:
                item.state = STATE_SENT
                item.last_error = None
                accepted_count += 1
            elif item.entity_id in rejected:
                self._backoff(item, rejected[item.entity_id])
            else:
                self._backoff(item, "missing in response")
        db.commit()
        return accepted_count, len(items) - accepted_count

    # ---------- 下发 ----------

    async def pull(self, since_version: int) -> dict[str, Any] | None:
        """拉取增量配置；304 或空响应返回 None。"""

        try:
            response = await self._request(
                "GET", "/sync/pull", params={"since_version": since_version}
            )
        except httpx.HTTPError as exc:
            logger.warning("sync pull failed: %s", exc)
            return None

        if response.status_code == 304:
            return None
        if response.status_code != 200:
            logger.warning("sync pull http %s", response.status_code)
            return None
        data: dict[str, Any] = response.json()
        return data

    # ---------- 内部 ----------

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = {"X-Device-Token": self.token}
        url = f"{self.base_url}{path}"
        if self._client is not None:
            return await self._client.request(method, url, headers=headers, **kwargs)
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.request(method, url, headers=headers, **kwargs)

    @staticmethod
    def _backoff(item: SyncQueueItem, reason: str) -> None:
        item.attempts += 1
        item.last_error = reason
        if item.attempts >= settings.sync_max_attempts:
            item.state = STATE_DEAD
            return
        delay = min(BACKOFF_BASE_SECONDS ** item.attempts, MAX_BACKOFF_SECONDS)
        item.state = STATE_FAILED
        item.next_attempt_at = utcnow() + timedelta(seconds=delay)

    @classmethod
    def _mark_failed(cls, db: Session, items: list[SyncQueueItem], reason: str) -> None:
        for item in items:
            cls._backoff(item, reason)
        db.commit()
