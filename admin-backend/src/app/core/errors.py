"""管理端业务异常与全局异常处理。"""

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.response import fail


class AppError(Exception):
    def __init__(self, code: int, msg: str, status_code: int = 400) -> None:
        super().__init__(msg)
        self.code = code
        self.msg = msg
        self.status_code = status_code


class UnauthorizedError(AppError):
    def __init__(self, msg: str = "请先登录") -> None:
        super().__init__(code=4010, msg=msg, status_code=401)


class ForbiddenError(AppError):
    def __init__(self, msg: str = "没有权限执行该操作") -> None:
        super().__init__(code=4030, msg=msg, status_code=403)


class NotFoundError(AppError):
    def __init__(self, msg: str = "资源不存在") -> None:
        super().__init__(code=4040, msg=msg, status_code=404)


class ConflictError(AppError):
    def __init__(self, msg: str = "操作冲突，请刷新后重试") -> None:
        super().__init__(code=4090, msg=msg, status_code=409)


async def app_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return JSONResponse(status_code=exc.status_code, content=fail(exc.code, exc.msg))


async def unexpected_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content=fail(5000, "服务暂时不可用，请稍后重试"))
