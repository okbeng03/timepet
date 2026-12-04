"""单元测试：唤醒词校验、动态关键词表与并发歧义（T044）。"""

from dataclasses import dataclass

import pytest

from app.core.errors import ValidationError
from app.voice.wakeword import (
    WakeWordDetector,
    build_keyword_table,
    validate_wake_word,
    wake_word_similarity_hint,
)


@dataclass(frozen=True)
class FakeUser:
    id: str
    name: str
    wake_word: str


USERS = [FakeUser("u1", "小美", "小卡小卡"), FakeUser("u2", "小刚", "皮皮鲁")]


@pytest.mark.parametrize("word", ["小卡", "小卡小卡", "皮皮鲁"])
def test_valid_wake_words(word: str) -> None:
    assert validate_wake_word(word) == word


def test_wake_word_trims_spaces() -> None:
    assert validate_wake_word("  小卡  ") == "小卡"


@pytest.mark.parametrize("word", ["卡", "小卡小卡小", "abc", "小卡!", "小 卡", ""])
def test_invalid_wake_words(word: str) -> None:
    with pytest.raises(ValidationError):
        validate_wake_word(word)


def test_keyword_table_is_built_from_user_text() -> None:
    table = build_keyword_table(USERS)

    assert table == [
        {"phrase": "小卡小卡", "user_id": "u1"},
        {"phrase": "皮皮鲁", "user_id": "u2"},
    ]


def test_keyword_table_tracks_user_changes() -> None:
    detector = WakeWordDetector(USERS)

    assert detector.keywords() == ["小卡小卡", "皮皮鲁"]

    detector.update_users([FakeUser("u1", "小美", "小星星")])

    assert detector.keywords() == ["小星星"]


def test_detect_single_wake_word() -> None:
    detector = WakeWordDetector(USERS)

    result = detector.detect("小卡小卡，现在几点啦")

    assert result.outcome == "success"
    assert result.user_id == "u1"
    assert result.matched_phrase == "小卡小卡"
    assert result.elapsed_ms >= 0


def test_detect_non_wake_word() -> None:
    detector = WakeWordDetector(USERS)

    result = detector.detect("今天天气真不错")

    assert result.outcome == "no_match"
    assert result.user_id is None
    assert result.matched_phrase == "今天天气真不错"


def test_detect_two_wake_words_is_ambiguous() -> None:
    detector = WakeWordDetector(USERS)

    result = detector.detect("小卡小卡 皮皮鲁")

    assert result.outcome == "ambiguous"
    assert result.user_id is None
    assert "小卡小卡" in result.matched_phrase
    assert "皮皮鲁" in result.matched_phrase


def test_similarity_hint_is_advisory_only() -> None:
    assert wake_word_similarity_hint("小卡", "小卡卡") is not None
    assert wake_word_similarity_hint("小卡", "皮皮鲁") is None
    # 仅提示，不阻断录入
    assert validate_wake_word("小卡") == "小卡"
