"""业务异常与全局异常处理：对外只暴露儿童可读文案，堆栈仅入日志。"""

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.response import fail


class AppError(Exception):
    """可预期的业务异常。"""

    def __init__(self, code: int, msg: str, status_code: int = 400) -> None:
        super().__init__(msg)
        self.code = code
        self.msg = msg
        self.status_code = status_code


class NotFoundError(AppError):
    def __init__(self, msg: str = "没有找到这个内容") -> None:
        super().__init__(code=4040, msg=msg, status_code=404)


class ConflictError(AppError):
    def __init__(self, msg: str = "这个操作现在做不了") -> None:
        super().__init__(code=4090, msg=msg, status_code=409)


class ValidationError(AppError):
    def __init__(self, msg: str = "我还不太明白，再说一次好吗") -> None:
        super().__init__(code=4220, msg=msg, status_code=422)


class ChatLimitReachedError(AppError):
    """每日聊天限额达限（FR-027）。"""

    def __init__(self, msg: str = "今天就聊到这里，我们去做任务吧") -> None:
        super().__init__(code=4290, msg=msg, status_code=429)


async def app_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """把 AppError 转为统一响应。"""

    assert isinstance(exc, AppError)
    return JSONResponse(status_code=exc.status_code, content=fail(exc.code, exc.msg))


async def unexpected_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    """未预期异常：不泄露内部细节。"""

    return JSONResponse(status_code=500, content=fail(5000, "我有点累了，等一下再试试"))
