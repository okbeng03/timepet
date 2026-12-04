"""录音留存（T137）：本地 7 天滚动删除，只保留元数据，绝不进入同步队列。"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.models.base import utcnow

RETENTION_DAYS = 7


class AudioRetention:
    """管理设备本地音频目录；不上行、不入同步队列、不记录音频内容。"""

    def __init__(self, directory: Path, *, retention_days: int = RETENTION_DAYS) -> None:
        self.directory = Path(directory)
        self.retention_days = retention_days
        self._metadata: list[dict[str, Any]] = []

    def register(self, path: Path) -> None:
        """仅登记文件引用（用于联调与清理），不采集内容。"""

        self._metadata.append({"path": str(path), "registered_at": utcnow().isoformat()})

    def metadata(self) -> list[dict[str, Any]]:
        return list(self._metadata)

    def pending_uploads(self) -> list[str]:
        """音频永不上行：返回空列表供同步守卫断言。"""

        return []

    def cleanup(self) -> int:
        """删除过期 wav 文件及其元数据；返回删除数量。"""

        cutoff = utcnow() - timedelta(days=self.retention_days)
        removed = 0
        if self.directory.exists():
            for item in self.directory.glob("*.wav"):
                modified = datetime.fromtimestamp(item.stat().st_mtime)
                if modified < cutoff:
                    item.unlink()
                    removed += 1
        self._metadata = [
            record for record in self._metadata if record["path"] not in {
                str(path) for path in self.directory.glob("*.wav")
            }
        ]
        return removed
