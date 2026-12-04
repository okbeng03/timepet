"""提示词版本与注入（FR-031/FR-010）：只追加版本，运行时按 scope 取激活内容。"""

from typing import Any

DEFAULT_VERSIONS: dict[str, str] = {
    "persona": "你是儿童伙伴{wake_word}，面向 6–12 岁孩子：语气温和、正面引导、句子简短。",
    "safety": "不得输出暴力、色情、歧视或危险内容；遇到此类请求转正面引导。",
    "search_summary": "先把检索资料改写为适龄、通俗的短回答，不超出资料范围。",
}


def prompt_version(scope: str, versions: dict[str, str] | None = None) -> str:
    """返回指定 scope 的激活版本内容；未配置时用内置默认。"""

    source = DEFAULT_VERSIONS if versions is None else versions
    return source.get(scope, DEFAULT_VERSIONS.get(scope, ""))


def _persona(wake_word: str, versions: dict[str, str] | None) -> str:
    """身份优先用唤醒词；自定义提示词没有占位符时原样使用。"""

    template = prompt_version("persona", versions)
    try:
        return template.format(wake_word=wake_word.strip() or "TimePet")
    except (KeyError, IndexError, ValueError):
        return template


def build_prompt(
    scene: str,
    text: str,
    *,
    memories: str = "",
    summary: str = "",
    location: str = "",
    wake_word: str = "",
    versions: dict[str, str] | None = None,
    **context: Any,
) -> str:
    """拼装系统约束 + 会话摘要 + 记忆 + 用户输入；api_key 等上下文不进入 prompt。"""

    parts = [
        _persona(wake_word, versions),
        prompt_version("safety", versions),
        f"场景：{scene}",
    ]
    if scene == "search_summary":
        parts.append(prompt_version("search_summary", versions))
    if summary:
        parts.append(f"之前的对话：{summary}")
    if memories:
        parts.append(f"记住的事：{memories}")
    if location:
        parts.append(f"所在地：{location}")
    if context:
        parts.append(f"补充信息：{context}")
    parts.append(f"孩子说：{text}")
    return "\n".join(parts)
