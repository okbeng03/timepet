"""开发用：幂等创建两个测试用户，便于浏览器语音联调。

用法（在 device-backend 目录）：
    .venv/bin/python scripts/seed_dev_users.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.models.db import SessionLocal, init_db  # noqa: E402
from app.services.users import create_user, list_users  # noqa: E402

DEFAULT_USERS = [("小美", "小卡小卡"), ("小刚", "皮皮鲁")]


def main() -> None:
    init_db()
    with SessionLocal() as db:
        existing = {user.wake_word for user in list_users(db)}
        for name, wake_word in DEFAULT_USERS:
            if wake_word in existing:
                print(f"skip {name} ({wake_word})")
                continue
            create_user(db, name=name, wake_word=wake_word)
            print(f"created {name} ({wake_word})")


if __name__ == "__main__":
    main()
