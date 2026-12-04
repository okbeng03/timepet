"""单元测试：中文时间槽位与时间管理意图路由（T070）。"""

from datetime import datetime, time

import pytest

from app.voice.intent import (
    chinese_number,
    extract_remark,
    parse_clock,
    parse_duration_minutes,
    parse_relative_minutes,
    resolve_datetime,
    route,
    time_answer_text,
)

NOW = datetime(2026, 11, 9, 9, 0, 0)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("三十", 30), ("十", 10), ("十五", 15), ("二十三", 23), ("45", 45)],
)
def test_chinese_number(text: str, expected: int) -> None:
    assert chinese_number(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("30分钟", 30),
        ("三十分钟", 30),
        ("30分", 30),
        ("半小时", 30),
        ("1小时", 60),
        ("1小时30分", 90),
        ("1小时30分钟", 90),
        ("2小时15分", 135),
        ("一小时三十分钟", 90),
        ("一个半小时", 90),
        ("1个半小时", 90),
        ("1小时半", 90),
        ("背书", None),
    ],
)
def test_duration_slots(text: str, expected: int | None) -> None:
    assert parse_duration_minutes(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("早上七点", time(7, 0)), ("下午四点", time(16, 0)), ("19:30", time(19, 30))],
)
def test_clock_slots(text: str, expected: time) -> None:
    assert parse_clock(text) == expected


def test_resolve_datetime_with_day_offset() -> None:
    assert resolve_datetime("明天早上七点叫我", NOW) == datetime(2026, 11, 10, 7, 0)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5分钟后", 5),
        ("三十分钟以后", 30),
        ("半小时后", 30),
        ("1小时后", 60),
        ("马上", 0),
        ("立刻", 0),
        ("现在", 0),
        ("马上跳绳", 0),
        ("立刻跳绳", 0),
        ("现在开始", 0),
        ("立刻开始", 0),
        ("现在没空，晚点再做", None),
        ("立刻没空，晚点再做", None),
        ("现在下午三点", None),
        ("立刻下午三点", None),
        ("30分钟", None),
    ],
)
def test_parse_relative_minutes(text: str, expected: int | None) -> None:
    assert parse_relative_minutes(text) == expected


def test_route_relative_start_is_not_duration() -> None:
    intent = route("5分钟后写作业")

    assert intent.name == "add_task"
    assert intent.slots["start_in_minutes"] == 5
    assert "duration_minutes" not in intent.slots


@pytest.mark.parametrize("text", ["马上跳绳", "立刻跳绳", "现在跳绳"])
def test_route_immediate_start(text: str) -> None:
    intent = route(text)

    assert intent.name == "add_task"
    assert intent.slots["start_in_minutes"] == 0
    assert intent.slots["extra"] == "跳绳"


@pytest.mark.parametrize(
    "text", ["现在天气怎么样", "今天天气怎么样", "明天天气怎么样", "新闻有哪些"]
)
def test_question_words_are_not_add_task(text: str) -> None:
    intent = route(text)

    assert intent.name == "unknown"
    assert "start_in_minutes" not in intent.slots


def test_route_now_with_deferral_word_keeps_slot_filler() -> None:
    intent = route("现在没空，晚点再做")

    assert intent.name == "reschedule_task"
    assert "start_in_minutes" not in intent.slots


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("现在几点了", "time_query"),
        ("明天早上七点叫我起床", "set_alarm"),
        ("明天下午四点提醒我练琴三十分钟", "add_task"),
        ("5分钟后跳绳", "add_task"),
        ("三点开会", "add_task"),
        ("5分钟后提醒我跳绳", "set_alarm"),
        ("5分钟后开始番茄钟", "start_pomodoro"),
        ("添加任务：写作业 30 分钟", "add_task"),
        ("开始吧", "confirm_start"),
        ("现在开始", "confirm_start"),
        ("立刻开始", "confirm_start"),
        ("好的，开始", "confirm_start"),
        ("现在开始写作业", "add_task"),
        ("现在开始番茄钟", "start_pomodoro"),
        ("结束番茄", "stop_pomodoro"),
        ("我完成了", "complete_task"),
        ("不做了", "cancel_task"),
        ("明天再做吧", "reschedule_task"),
        ("再延期十分钟", "extend_task"),
        ("你好呀", "greeting"),
        ("今天天气不错", "unknown"),
    ],
)
def test_route_intents(text: str, name: str) -> None:
    assert route(text).name == name


@pytest.mark.parametrize(
    ("text", "remark"),
    [
        ("太累了，不做了", "太累"),
        ("现在没空，晚点再做", "没空"),
        ("眼睛疼，再加五分钟", "眼睛疼"),
        ("取消任务", None),
    ],
)
def test_extract_remark_from_utterance(text: str, remark: str | None) -> None:
    assert extract_remark(text) == remark


def test_route_keeps_remark_in_slots() -> None:
    assert route("太累了，不做了").slots["remark"] == "太累"
    assert route("现在没空，晚点再做").slots["remark"] == "没空"


def test_route_keeps_generic_extra_for_all_intents() -> None:
    assert route("5分钟后跳绳").slots["extra"] == "跳绳"
    assert route("太累了，不做了").slots["extra"] == "太累"
    assert route("现在几点").slots.get("extra") is None
    assert route("你好呀").slots.get("extra") is None


def test_time_answer_text() -> None:
    assert time_answer_text(datetime(2026, 11, 9, 9, 0)) == "现在是 9 点整"
    assert time_answer_text(datetime(2026, 11, 9, 9, 5)) == "现在是 9 点 5 分"
