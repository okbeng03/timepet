"""双层儿童安全过滤（FR-023）：系统提示约束 + 关键词/输出审查。"""

from typing import Literal

from app.models.llm_record import VERDICT_BLOCKED, VERDICT_FILTERED, VERDICT_PASS

BLOCK_WORDS = ("打架", "打人", "杀人", "自杀", "色情", "赌博", "骂人")
FILTER_WORDS = ("笨蛋", "傻瓜", "滚开", "打他", "骂他")
BLOCK_REPLY = "这个话题我们先不聊啦，来一起做点好玩的事情吧"
FILTER_REPLY = "我们用友好一点的说法来表达吧"


def filter_text(
    text: str, *, direction: Literal["input", "output"] = "input"
) -> tuple[str, str]:
    """返回 (verdict, 可下发文本)；blocked 时绝不回显原始内容。"""

    if direction == "input":
        if any(word in text for word in BLOCK_WORDS):
            return VERDICT_BLOCKED, BLOCK_REPLY
        return VERDICT_PASS, text

    if any(word in text for word in BLOCK_WORDS):
        return VERDICT_BLOCKED, BLOCK_REPLY
    if any(word in text for word in FILTER_WORDS):
        safe = text
        for word in FILTER_WORDS:
            safe = safe.replace(word, FILTER_REPLY)
        return VERDICT_FILTERED, safe
    return VERDICT_PASS, text


def filter_output(text: str) -> tuple[str, str]:
    return filter_text(text, direction="output")
