"""密码哈希与强度校验（FR-019：≥8 位含大小写与数字）。"""

import re

import bcrypt

MIN_LENGTH = 8


def hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(raw.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def password_is_strong(raw: str) -> bool:
    """长度 ≥8 且包含小写、大写与数字。"""

    if len(raw) < MIN_LENGTH:
        return False
    return bool(re.search(r"[a-z]", raw) and re.search(r"[A-Z]", raw) and re.search(r"\d", raw))
