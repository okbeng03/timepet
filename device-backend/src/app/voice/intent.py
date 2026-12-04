"""本地意图模板引擎：中文时间/时长槽位（FR-005~FR-009，T054/T070）。"""

import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any, Literal

from app.models.base import local_to_utc_naive, utc_naive_to_local

IntentName = Literal[
    "greeting",
    "time_query",
    "set_alarm",
    "stop_alarm",
    "snooze_alarm",
    "delete_alarm",
    "add_task",
    "confirm_start",
    "cancel_task",
    "complete_task",
    "reschedule_task",
    "extend_task",
    "start_pomodoro",
    "stop_pomodoro",
    "unknown",
]

_TIME_KEYWORDS = ("几点", "什么时间", "报时", "现在时间")
_GREETING_KEYWORDS = ("你好", "嗨", "在吗", "早上好", "晚上好", "你好呀")
_CONFIRM_WORDS = ("开始吧", "开始", "好的", "好呀", "确认", "可以")
_COMPLETE_WORDS = ("完成了", "我完成了", "做完了", "做完啦")
_CANCEL_WORDS = ("不做了", "不想做", "取消", "算了")
_EXTEND_WORDS = ("延期", "再多", "加几分钟", "加一点时间")
_RESCHEDULE_WORDS = ("改期", "换个时间", "晚点做", "晚点再做", "明天再做")
# 资讯/问句信号：这些说法即使带「现在/明天」等时间词也不该创建任务
_QUESTION_WORDS = (
    "天气", "新闻", "查一下", "搜索", "资料", "为什么", "怎么", "什么是", "多少", "谁", "吗"
)
_TASK_EVIDENCE_WORDS = (
    "任务", "计划", "作业", "练琴", "背书", "添加", "新建", "创建", "开始",
    "番茄", "专注", "休息", "闹钟", "叫我起床", "提醒我",
)

UNKNOWN_REPLY = "我还不太明白，再说一次好吗？"

_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}

_DAY_OFFSETS = (("后天", 2), ("明天", 1), ("今天", 0), ("现在", 0))
_PERIODS = ("凌晨", "早上", "上午", "中午", "下午", "晚上")
_NUMBER = r"(\d+|[一二两三四五六七八九十]+)"
_RELATIVE_SUFFIX = r"\s*(?:以后|之后|后)"
_RELATIVE_DURATION_PATTERNS = (
    rf"{_NUMBER}\s*分(?:钟)?{_RELATIVE_SUFFIX}",
    rf"{_NUMBER}\s*个?\s*半\s*小时{_RELATIVE_SUFFIX}",
    rf"{_NUMBER}\s*个?\s*小时{_RELATIVE_SUFFIX}",
    rf"半\s*小时{_RELATIVE_SUFFIX}",
)


_IMMEDIATE_BLOCK_WORDS = ("没空", "不行", "等下", "晚点", "改期", "延期", "明天", "后天")
_IMMEDIATE_WORDS = ("马上", "立刻", "现在")
_IMMEDIATE_PATTERN = "|".join(_IMMEDIATE_WORDS)


def strip_relative_minutes(text: str) -> str:
    """移除相对开始时间表达，剩余部分用于解析任务时长/名称。"""

    value = text
    for pattern in _RELATIVE_DURATION_PATTERNS:
        value = re.sub(pattern, "", value)
    value = re.sub(rf"^(?:{_IMMEDIATE_PATTERN})", "", value.strip())
    return value


@dataclass(frozen=True)
class Intent:
    name: IntentName
    slots: dict[str, Any] = field(default_factory=dict)
    raw: str = ""


def chinese_number(text: str) -> int | None:
    """解析 0–99 的中文数字；也接受阿拉伯数字。"""

    if not text:
        return None
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if "十" in text:
        head, _, tail = text.partition("十")
        tens = _DIGITS.get(head, 1) if head else 1
        ones = _DIGITS.get(tail, 0) if tail else 0
        return tens * 10 + ones
    return _DIGITS.get(text)


def parse_duration_minutes(text: str) -> int | None:
    """解析「30分钟」「半小时」「1小时」「1小时30分」「一个半小时」。"""

    number = r"(\d+|[一二两三四五六七八九十]+)"

    half_hour = re.search(rf"{number}\s*个?\s*半\s*小时", text)
    if half_hour is None:
        half_hour = re.search(rf"{number}\s*小时半", text)
    if half_hour is not None:
        hours = chinese_number(half_hour.group(1))
        if hours is not None:
            return hours * 60 + 30

    combined = re.search(
        rf"{number}\s*个?\s*小时\s*(\d+|[一二两三四五六七八九十]+)\s*分(?:钟)?",
        text,
    )
    if combined is not None:
        hours = chinese_number(combined.group(1))
        minutes = chinese_number(combined.group(2))
        if hours is not None and minutes is not None:
            return hours * 60 + minutes

    if "半小时" in text:
        return 30

    hour_match = re.search(rf"{number}\s*个?\s*小时", text)
    if hour_match is not None:
        hours = chinese_number(hour_match.group(1))
        return hours * 60 if hours is not None else None

    minute_match = re.search(rf"{number}\s*分(?:钟)?", text)
    if minute_match is not None:
        return chinese_number(minute_match.group(1))
    return None


def parse_relative_minutes(text: str) -> int | None:
    """解析「5分钟后」「马上」「立刻」等相对起始时间。"""

    match = re.search(rf"{_NUMBER}\s*分(?:钟)?{_RELATIVE_SUFFIX}", text)
    if match is not None:
        return chinese_number(match.group(1))
    match = re.search(rf"{_NUMBER}\s*个?\s*半\s*小时{_RELATIVE_SUFFIX}", text)
    if match is not None:
        hours = chinese_number(match.group(1))
        return hours * 60 + 30 if hours is not None else None
    match = re.search(rf"{_NUMBER}\s*个?\s*小时{_RELATIVE_SUFFIX}", text)
    if match is not None:
        hours = chinese_number(match.group(1))
        return hours * 60 if hours is not None else None
    if re.search(rf"半\s*小时{_RELATIVE_SUFFIX}", text) is not None:
        return 30
    if (
        re.search(_IMMEDIATE_PATTERN, text) is not None
        and parse_clock(text) is None
        and not any(word in text for word in _IMMEDIATE_BLOCK_WORDS)
    ):
        return 0
    return None


def parse_clock(text: str) -> time | None:
    """解析「早上七点」「下午四点二十」「19:00」。"""

    match = re.search(
        r"(凌晨|早上|上午|中午|下午|晚上)?\s*(\d{1,2}|[一二两三四五六七八九十]+)\s*[点:：]\s*"
        r"(\d{1,2}|[一二两三四五六七八九十]+)?\s*分?",
        text,
    )
    if not match:
        return None
    period, hour_text, minute_text = match.groups()
    hour = chinese_number(hour_text)
    minute = 30 if "点半" in text else (chinese_number(minute_text) if minute_text else 0)
    if hour is None or minute is None or not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    if period in ("下午", "晚上") and hour < 12:
        hour += 12
    if period == "中午" and hour < 11:
        hour += 12
    return time(hour=hour % 24, minute=minute)


def parse_day_offset(text: str) -> int:
    for word, offset in _DAY_OFFSETS:
        if word in text:
            return offset
    return 0


def resolve_datetime(text: str, now: datetime) -> datetime | None:
    """把「明天早上七点」解析为具体时刻；无时间信息返回 None。"""

    clock = parse_clock(text)
    if clock is None:
        return None
    return datetime.combine(now.date(), clock) + timedelta(days=parse_day_offset(text))


def clock_to_utc(clock: time, now: datetime, *, day_offset: int = 0) -> datetime:
    """把本地墙钟时间（可带天数偏移）转成 naive UTC；now 为 naive UTC。"""

    local_now = utc_naive_to_local(now)
    local_value = datetime.combine(local_now.date(), clock) + timedelta(days=day_offset)
    return local_to_utc_naive(local_value)


def resolve_datetime_utc(text: str, now: datetime) -> datetime | None:
    """解析用户说的本地时间；now 为 naive UTC，返回 naive UTC 时刻。"""

    clock = parse_clock(text)
    if clock is None:
        return None
    return clock_to_utc(clock, now, day_offset=parse_day_offset(text))


def _is_confirm_start(text: str) -> bool:
    """识别「开始 / 现在开始 / 好的，开始」等确认开始说法。"""

    value = text.strip().rstrip("。！!，, ")
    value = re.sub(r"^(?:现在|马上|立刻|那就|好的|好)[，,\s]*", "", value)
    return value in _CONFIRM_WORDS


_REMARK_SPLIT_RE = re.compile(r"[，,。！!；;、]")


def extract_extra(text: str, *, task_name: str | None = None) -> str | None:
    """从原话中剥离意图词、槽位表达和任务名，提取剩余的口语信息。"""

    action_words = (
        *_GREETING_KEYWORDS,
        *_TIME_KEYWORDS,
        *_CONFIRM_WORDS,
        *_COMPLETE_WORDS,
        *_CANCEL_WORDS,
        *_EXTEND_WORDS,
        *_RESCHEDULE_WORDS,
        "取消任务",
        "改期",
        "延期",
        "延长",
        "再加",
        "多做一会儿",
        "任务",
        "计划",
        "作业",
        "练琴",
        "背书",
        "添加",
        "新建",
        "创建",
        "建",
        "帮我建",
        "给我建",
        "开始",
        "番茄钟",
        "专注",
        "休息",
        "停",
        "停止",
        "闹钟",
        "叫我起床",
        "提醒我",
        "设个",
        "设",
        "看天气",
        "查一下",
        "搜索",
    )
    time_words = ("马上", "立刻", *(word for word, _ in _DAY_OFFSETS))
    time_patterns = (
        *_RELATIVE_DURATION_PATTERNS,
        rf"{_NUMBER}\s*个?\s*小时\s*{_NUMBER}\s*分(?:钟)?",
        rf"{_NUMBER}\s*个?\s*半\s*小时",
        rf"{_NUMBER}\s*个?\s*小时",
        rf"{_NUMBER}\s*分(?:钟)?",
        r"(?:凌晨|早上|上午|中午|下午|晚上)?\s*"
        r"(?:\d{1,2}|[一二两三四五六七八九十]+)\s*[点:：]\s*"
        r"(?:\d{1,2}|[一二两三四五六七八九十]+)?\s*分?",
    )
    pieces: list[str] = []
    for clause in _REMARK_SPLIT_RE.split(text.strip()):
        item = clause.strip()
        if not item:
            continue
        for word in (*action_words, *time_words):
            item = item.replace(word, "")
        if task_name:
            item = item.replace(task_name, "")
        for pattern in time_patterns:
            item = re.sub(pattern, "", item)
        item = re.sub(r"^(?:帮我|给我|请|就|那|然后|想|要)+", "", item.strip())
        item = item.strip(" 的了呀啊吧呢嘛")
        if len(item) >= 2 and item not in {"任务", "计划", "现在", "时间"}:
            pieces.append(item)
    return " ".join(pieces) or None


extract_remark = extract_extra


def route(text: str) -> Intent:
    """规则优先：时间管理意图先于闲聊/问候。"""

    slots: dict[str, Any] = {}
    extra = extract_extra(text)
    if extra:
        slots["extra"] = extra
    relative_minutes = parse_relative_minutes(text)
    if relative_minutes is not None:
        slots["start_in_minutes"] = relative_minutes
        duration_text = strip_relative_minutes(text)
    else:
        duration_text = text
    minutes = parse_duration_minutes(duration_text)
    if minutes is not None:
        slots["duration_minutes"] = minutes
    clock = parse_clock(text)
    if clock is not None:
        slots["at"] = clock.isoformat()
    slots["day_offset"] = parse_day_offset(text)

    if any(keyword in text for keyword in ("结束番茄", "停止番茄", "不番茄了")):
        return Intent(name="stop_pomodoro", slots=slots, raw=text)

    if "番茄" in text and any(word in text for word in ("开始", "专注", "启动")):
        return Intent(name="start_pomodoro", slots=slots, raw=text)

    if any(keyword in text for keyword in ("删除闹钟", "取消闹钟", "删掉闹钟", "移除闹钟")):
        return Intent(name="delete_alarm", slots=slots, raw=text)

    if any(keyword in text for keyword in ("再睡", "过会提醒", "过一会提醒", "贪睡", "稍后提醒")):
        return Intent(name="snooze_alarm", slots=slots, raw=text)

    if any(keyword in text for keyword in ("结束闹钟", "停闹钟", "关闭闹钟", "闹钟停", "别响了")):
        return Intent(name="stop_alarm", slots=slots, raw=text)

    if any(keyword in text for keyword in _TIME_KEYWORDS):
        return Intent(name="time_query", slots=slots, raw=text)

    if any(keyword in text for keyword in ("延期", "再多", "加几分钟", "延长")):
        remark = extra
        if remark:
            slots["remark"] = remark
        return Intent(name="extend_task", slots=slots, raw=text)

    if any(keyword in text for keyword in (*_RESCHEDULE_WORDS, "换个时间", "晚点再做")):
        remark = extra
        if remark:
            slots["remark"] = remark
        return Intent(name="reschedule_task", slots=slots, raw=text)

    if any(keyword in text for keyword in _CANCEL_WORDS):
        remark = extra
        if remark:
            slots["remark"] = remark
        return Intent(name="cancel_task", slots=slots, raw=text)

    if any(keyword in text for keyword in _COMPLETE_WORDS):
        return Intent(name="complete_task", slots=slots, raw=text)

    if _is_confirm_start(text):
        return Intent(name="confirm_start", slots=slots, raw=text)

    has_task_word = any(
        keyword in text for keyword in ("任务", "计划", "作业", "练琴", "背书")
    )
    has_add_verb = any(
        keyword in text for keyword in ("添加", "新建", "创建", "建", "帮我建", "给我建", "开始")
    )
    if has_task_word and (
        has_add_verb
        or minutes is not None
        or clock is not None
        or relative_minutes is not None
    ):
        return Intent(name="add_task", slots=slots, raw=text)

    if any(keyword in text for keyword in ("闹钟", "叫我起床", "提醒我")):
        return Intent(name="set_alarm", slots=slots, raw=text)

    # 「现在天气怎么样」这类问句不应因「现在/明天」被当成立刻开始的任务。
    # 仍保留任务动词/任务名词的证据，避免误伤「现在开始写作业」。
    if any(word in text for word in _QUESTION_WORDS) and not any(
        word in text for word in _TASK_EVIDENCE_WORDS
    ):
        slots.pop("start_in_minutes", None)
        return Intent(name="unknown", slots=slots, raw=text)

    # 有开始时间但不属于闹钟/番茄/时间查询等明确场景时，按新任务处理。
    # 例如「5分钟后跳绳」「三点开会」：任务名由 executor._task_name 从原话剥离时间得到。
    if (
        relative_minutes is not None
        or clock is not None
        or slots["day_offset"] != 0
    ):
        return Intent(name="add_task", slots=slots, raw=text)

    if any(keyword in text for keyword in _GREETING_KEYWORDS):
        return Intent(name="greeting", slots=slots, raw=text)

    return Intent(name="unknown", slots=slots, raw=text)


def time_answer_text(now: datetime) -> str:
    """语音播报当前时间（24 小时制）。"""

    hour = now.hour
    minute = now.minute
    if minute == 0:
        return f"现在是 {hour} 点整"
    return f"现在是 {hour} 点 {minute} 分"
