"""统一响应包装 `{code, data, msg}`（msg 儿童可读，FR-023）。"""

from typing import Any


def ok(data: Any = None, msg: str = "好的") -> dict[str, Any]:
    """成功响应。"""

    return {"code": 0, "data": data, "msg": msg}


def fail(code: int, msg: str) -> dict[str, Any]:
    """业务失败响应；`code` 非 0，`msg` 面向儿童可读。"""

    return {"code": code, "data": None, "msg": msg}
