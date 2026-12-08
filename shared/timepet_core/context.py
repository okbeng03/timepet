"""操作者上下文：由 API/服务层设置，审计字段自动读取。"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

UNKNOWN_ACTOR = "system:unknown"

_actor: ContextVar[str] = ContextVar("timepet_actor", default=UNKNOWN_ACTOR)


def current_actor() -> str:
    return _actor.get()


def set_actor(actor: str) -> object:
    """设置当前操作者，返回 token 供 reset_actor 使用。"""

    return _actor.set(actor)


def reset_actor(token: object) -> None:
    _actor.reset(token)  # type: ignore[arg-type]


@contextmanager
def actor_scope(actor: str) -> Iterator[None]:
    token = set_actor(actor)
    try:
        yield
    finally:
        reset_actor(token)
