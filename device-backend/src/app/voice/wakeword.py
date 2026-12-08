"""唤醒词校验与动态关键词表（FR-001/FR-030，CHK033 决议）。

唤醒词由家长录入 2–4 个汉字，不限字表、不依赖预设词库；设备端据此动态生成
Vosk 关键词表。不设静态相似度阈值，识别效果以 WakeAttempt 记录持续评估。
"""

import re
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Protocol

from app.core.errors import ValidationError

MIN_LENGTH = 2
MAX_LENGTH = 4
_HANZI_ONLY = re.compile(r"^[\u4e00-\u9fff]+$")
_NOISE = re.compile(r"[\s，。！？、,.!?~～]+")

OUTCOME_SUCCESS = "success"
OUTCOME_NO_MATCH = "no_match"
OUTCOME_AMBIGUOUS = "ambiguous"

SIMILARITY_HINT = "两个唤醒词有点像，容易听混，要不要换一个呀？"


class WakeWordUser(Protocol):
    """检测所需的最小用户字段（只读，兼容 ORM 与测试替身）。"""

    @property
    def id(self) -> str: ...

    @property
    def wake_word(self) -> str: ...


@dataclass(frozen=True)
class WakeResult:
    """一次唤醒判定结果；`elapsed_ms` 为本地匹配耗时打点。"""

    outcome: str
    matched_phrase: str
    elapsed_ms: float
    user_id: str | None = None


def validate_wake_word(word: str) -> str:
    """校验 2–4 个汉字；返回去除首尾空白后的唤醒词。"""

    trimmed = word.strip()
    if not _HANZI_ONLY.fullmatch(trimmed):
        raise ValidationError("唤醒词要用汉字哦，2 到 4 个字")
    if not MIN_LENGTH <= len(trimmed) <= MAX_LENGTH:
        raise ValidationError("唤醒词要 2 到 4 个字哦")
    return trimmed


def best_substring_similarity(text: str, word: str) -> float:
    """长句中与唤醒词等长的最佳子串相似度，避免长句稀释短唤醒词。"""

    normalized = _NOISE.sub("", text)
    target = _NOISE.sub("", word)
    if not normalized or not target:
        return 0.0
    size = len(target)
    if len(normalized) <= size:
        return SequenceMatcher(None, normalized, target).ratio()
    return max(
        SequenceMatcher(None, normalized[index : index + size], target).ratio()
        for index in range(len(normalized) - size + 1)
    )


def nearest_wake_word(text: str, words: Sequence[str]) -> tuple[float, str | None]:
    """返回与识别文本最接近的唤醒词及其相似度。"""

    best_score = 0.0
    best_word: str | None = None
    for word in words:
        score = best_substring_similarity(text, word)
        if best_word is None or score > best_score:
            best_score, best_word = score, word
    return best_score, best_word


def wake_word_similarity_hint(first: str, second: str) -> str | None:
    """相近提示（仅提示、不阻断录入；无静态阈值判定成败）。"""

    left, right = first.strip(), second.strip()
    if not left or not right:
        return None
    if left in right or right in left:
        return SIMILARITY_HINT
    shared = len(set(left) & set(right))
    if shared / min(len(left), len(right)) >= 0.5:
        return SIMILARITY_HINT
    return None


def build_keyword_table(users: Iterable[WakeWordUser]) -> list[dict[str, str]]:
    """生成 Vosk 关键词表：短语直接取用户文本，无需人工音素标注。"""

    return [
        {"phrase": user.wake_word, "user_id": user.id}
        for user in users
        if user.wake_word
    ]


class WakeWordDetector:
    """基于当前用户集合做子串匹配；两个唤醒词同时命中即并发歧义。"""

    def __init__(
        self,
        users: Sequence[WakeWordUser],
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._clock = clock
        self._users: list[WakeWordUser] = []
        self.update_users(users)

    def update_users(self, users: Sequence[WakeWordUser]) -> None:
        """用户/唤醒词变更后重建关键词表。"""

        self._users = [user for user in users if user.wake_word]

    def keywords(self) -> list[str]:
        return [user.wake_word for user in self._users]

    def keyword_table(self) -> list[dict[str, str]]:
        return build_keyword_table(self._users)

    def detect(self, text: str) -> WakeResult:
        """识别文本中的唤醒词；返回 success / no_match / ambiguous。"""

        start = self._clock()
        normalized = _NOISE.sub("", text)
        hits = [user for user in self._users if user.wake_word in normalized]
        elapsed_ms = (self._clock() - start) * 1000

        if len(hits) >= 2:
            phrase = "、".join(user.wake_word for user in hits)
            return WakeResult(
                outcome=OUTCOME_AMBIGUOUS,
                matched_phrase=phrase,
                elapsed_ms=elapsed_ms,
            )
        if len(hits) == 1:
            hit = hits[0]
            return WakeResult(
                outcome=OUTCOME_SUCCESS,
                matched_phrase=hit.wake_word,
                elapsed_ms=elapsed_ms,
                user_id=hit.id,
            )
        return WakeResult(
            outcome=OUTCOME_NO_MATCH,
            matched_phrase=text.strip(),
            elapsed_ms=elapsed_ms,
        )
