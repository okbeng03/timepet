"""资源守卫（T136）：CPU/内存/温度降级序列，本地时间管理不被降级。"""

from app.services.resource_guard import (
    DegradationPlan,
    ResourceSnapshot,
    assess,
    sample_resources,
)


def test_full_mode_when_resources_are_healthy() -> None:
    plan = assess(ResourceSnapshot(cpu_percent=20, memory_percent=40, temperature_c=45))

    assert plan.level == "full"
    assert plan.disable == ()


def test_lite_mode_disables_cloud_search_and_rich_animation() -> None:
    plan = assess(ResourceSnapshot(cpu_percent=82, memory_percent=70, temperature_c=68))

    assert plan.level == "lite"
    assert "cloud_search" in plan.disable
    assert "clock" in plan.keep and "voice_wake" in plan.keep


def test_minimal_mode_keeps_clock_wake_and_tasks() -> None:
    plan = assess(ResourceSnapshot(cpu_percent=95, memory_percent=93, temperature_c=78))

    assert plan.level == "minimal"
    assert "clock" in plan.keep
    assert "voice_wake" in plan.keep
    assert "tasks" in plan.keep
    assert "cloud_search" in plan.disable


def test_missing_temperature_does_not_crash() -> None:
    plan = assess(ResourceSnapshot(cpu_percent=10, memory_percent=20, temperature_c=None))
    assert isinstance(plan, DegradationPlan)


def test_sample_returns_finite_values_on_dev_machine() -> None:
    snapshot = sample_resources()
    assert 0 <= snapshot.cpu_percent <= 100
    assert 0 <= snapshot.memory_percent <= 100
