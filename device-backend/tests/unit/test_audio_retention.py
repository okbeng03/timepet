"""录音留存（T137）：本地 7 天滚动删除、无上行、只保留元数据。"""

from datetime import timedelta
from pathlib import Path

from app.models.base import utcnow
from app.services.audio_retention import AudioRetention


def test_cleanup_removes_files_older_than_seven_days(tmp_path: Path) -> None:
    old = tmp_path / "old.wav"
    fresh = tmp_path / "fresh.wav"
    old.write_bytes(b"old")
    fresh.write_bytes(b"fresh")
    old_time = utcnow() - timedelta(days=8)
    import os

    os.utime(old, (old_time.timestamp(), old_time.timestamp()))
    retention = AudioRetention(tmp_path)

    removed = retention.cleanup()

    assert removed == 1
    assert not old.exists()
    assert fresh.exists()


def test_no_audio_is_ever_queued_for_upload(tmp_path: Path) -> None:
    sample = tmp_path / "sample.wav"
    sample.write_bytes(b"data")
    retention = AudioRetention(tmp_path)
    retention.register(sample)

    assert retention.pending_uploads() == []
    assert len(retention.metadata()) == 1
    assert retention.metadata()[0]["path"] == str(sample)
