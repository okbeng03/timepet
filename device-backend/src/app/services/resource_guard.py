"""资源守卫（T136）：CPU/内存/温度过高时按序降级，本地时间管理永不关闭。"""

import logging
import os
from dataclasses import dataclass, field
from typing import Literal

logger = logging.getLogger(__name__)

KEEP_CORE = ("clock", "voice_wake", "tasks")
DISABLE_LITE = ("cloud_search", "rich_animation")
DISABLE_MINIMAL = DISABLE_LITE + ("ai_chat", "theme_transition")


@dataclass(frozen=True)
class ResourceSnapshot:
    """一次采样；无温度传感器的设备 `temperature_c=None`。"""

    cpu_percent: float
    memory_percent: float
    temperature_c: float | None = None


@dataclass(frozen=True)
class DegradationPlan:
    """降级计划；`keep` 只包含不可关闭的核心能力。"""

    level: Literal["full", "lite", "minimal"]
    disable: tuple[str, ...] = ()
    keep: tuple[str, ...] = field(default_factory=lambda: KEEP_CORE)


def assess(snapshot: ResourceSnapshot) -> DegradationPlan:
    """阈值：CPU 80/90、内存 85/92、温度 70/75（摄氏度）。"""

    hot = snapshot.temperature_c if snapshot.temperature_c is not None else 0.0
    if snapshot.cpu_percent >= 90 or snapshot.memory_percent >= 92 or hot >= 75:
        return DegradationPlan(level="minimal", disable=DISABLE_MINIMAL)
    if snapshot.cpu_percent >= 80 or snapshot.memory_percent >= 85 or hot >= 70:
        return DegradationPlan(level="lite", disable=DISABLE_LITE)
    return DegradationPlan(level="full")


def sample_resources() -> ResourceSnapshot:
    """stdlib 采样：Linux 读 /proc，其他平台返回 0/可用内存比例。"""

    cpu = 0.0
    try:
        with open("/proc/stat", encoding="ascii") as handle:
            fields = handle.readline().split()[1:5]
        values = [float(item) for item in fields]
        total = sum(values)
        # 单次采样无时间窗，作为瞬时负载的粗略代理；生产由守护进程持续采样。
        cpu = min(100.0, max(0.0, values[0] / total * 100)) if total else 0.0
    except (OSError, ValueError, IndexError):
        cpu = 0.0

    memory = 0.0
    try:
        total_kb = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024
        available_kb = os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024
        memory = (1 - available_kb / total_kb) * 100 if total_kb else 0.0
    except (OSError, ValueError, ZeroDivisionError):
        memory = 0.0

    temperature: float | None = None
    for path in (
        "/sys/class/thermal/thermal_zone0/temp",
        "/sys/devices/virtual/thermal/thermal_zone0/temp",
    ):
        try:
            with open(path, encoding="ascii") as handle:
                temperature = int(handle.read().strip()) / 1000
            break
        except (OSError, ValueError):
            continue

    snapshot = ResourceSnapshot(cpu, memory, temperature)
    plan = assess(snapshot)
    if plan.level != "full":
        logger.warning("resource degradation level=%s snapshot=%s", plan.level, snapshot)
    return snapshot
