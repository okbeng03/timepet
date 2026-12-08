#!/usr/bin/env python3
"""把旧 device.db / admin.db 合并到共享 data/timepet.db。

先分别启动一次两端服务（或执行两端的 init_db()）建好共享库结构，再运行本脚本。
设备权威表取 device.db，管理端专属表取 admin.db，镜像表不再迁移。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED_DB = ROOT / "data" / "timepet.db"
DEVICE_DB = ROOT / "device-backend" / "device.db"
ADMIN_DB = ROOT / "admin-backend" / "admin.db"

DEVICE_TABLES = (
    "users",
    "tasks",
    "countdowns",
    "pomodoro_sessions",
    "alarms",
    "points_records",
    "points_rules",
    "usage_limits",
    "ui_schemas",
    "themes",
    "component_registrations",
    "provider_configs",
    "scene_model_routes",
    "llm_records",
    "conversations",
    "conversation_turns",
    "wake_attempts",
    "memories",
)

ADMIN_TABLES = (
    "admin_user",
    "admin_safety_cases",
    "admin_eval_runs",
    "admin_prompt_versions",
    "admin_wake_config",
)

AUDIT_DEFAULTS = {
    "created_by": "'system:migration'",
    "modified_by": "'system:migration'",
    "row_version": "1",
}


def _columns(conn: sqlite3.Connection, schema: str, table: str) -> list[str]:
    rows = conn.execute(f"PRAGMA {schema}.table_info({table})").fetchall()
    return [str(row[1]) for row in rows]


def _copy_table(conn: sqlite3.Connection, source: str, table: str) -> int:
    target_columns = _columns(conn, "main", table)
    if not target_columns:
        print(f"[skip] {table}: 共享库中没有该表")
        return 0

    source_columns = set(_columns(conn, source, table))
    if not source_columns:
        print(f"[skip] {source}.{table}: 源库中没有该表")
        return 0

    columns: list[str] = []
    values: list[str] = []
    for column in target_columns:
        if column in source_columns:
            columns.append(column)
            values.append(column)
        elif column in AUDIT_DEFAULTS:
            columns.append(column)
            values.append(AUDIT_DEFAULTS[column])

    if not columns:
        print(f"[skip] {source}.{table}: 无可用列")
        return 0

    sql = (
        f"INSERT OR IGNORE INTO main.{table} ({', '.join(columns)}) "
        f"SELECT {', '.join(values)} FROM {source}.{table}"
    )
    before = conn.total_changes
    conn.execute(sql)
    count = conn.total_changes - before
    print(f"[copy] {source}.{table} -> {table}: {count} rows")
    return count


def main() -> None:
    if not SHARED_DB.exists():
        raise SystemExit(f"共享库不存在，请先初始化: {SHARED_DB}")

    conn = sqlite3.connect(SHARED_DB)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        if DEVICE_DB.exists():
            conn.execute("ATTACH DATABASE ? AS device", (str(DEVICE_DB),))
        if ADMIN_DB.exists():
            conn.execute("ATTACH DATABASE ? AS admin", (str(ADMIN_DB),))

        for table in DEVICE_TABLES:
            _copy_table(conn, "device", table)
        for table in ADMIN_TABLES:
            _copy_table(conn, "admin", table)

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
