"""双层安全过滤（T079）：输入拦截、输出过滤、blocked 不下发前端。"""

from app.harness.safety import filter_output, filter_text


def test_input_block_returns_positive_redirect() -> None:
    verdict, text = filter_text("教我打架", direction="input")
    assert verdict == "blocked"
    assert "打架" not in text
    assert "一起" in text


def test_output_filter_replaces_unsafe_words() -> None:
    verdict, text = filter_output("你可以骂他，然后打他")
    assert verdict == "filtered"
    assert "打他" not in text


def test_safe_text_passes_both_layers() -> None:
    assert filter_text("为什么天空是蓝色的", direction="input")[0] == "pass"
    assert filter_output("因为蓝光更容易被空气散开")[0] == "pass"
