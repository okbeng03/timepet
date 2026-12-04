"""harness 公共结果定义：供 pipeline 与场景执行器共享，避免循环依赖。"""

from dataclasses import dataclass

FAILED_REPLY = "我暂时联系不到外面的朋友，等一下再试试吧"


@dataclass(frozen=True)
class HarnessResult:
    """harness 输出；`failed=True` 时 `text` 必为可播报的失败提示。"""

    text: str
    verdict: str
    failed: bool
    latency_ms: int
    model: str
    capability: str
    session_id: str | None
    record_id: str | None = None
    first_token_ms: int = 0


@dataclass(frozen=True)
class HarnessDelta:
    """流式输出的一个可播报片段。"""

    text: str


@dataclass(frozen=True)
class HarnessDone:
    """流式结束事件，携带与普通 `run_harness` 一致的结果。"""

    result: HarnessResult
