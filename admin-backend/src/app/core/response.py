"""统一响应包装 `{code, data, msg}`（管理端 msg 面向家长/管理员）。"""

from typing import Any


def ok(data: Any = None, msg: str = "操作成功") -> dict[str, Any]:
    return {"code": 0, "data": data, "msg": msg}


def fail(code: int, msg: str) -> dict[str, Any]:
    return {"code": code, "data": None, "msg": msg}
