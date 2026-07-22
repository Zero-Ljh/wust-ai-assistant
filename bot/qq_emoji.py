"""QQ 表情参考工具——提供分类好的 Unicode emoji 供 system prompt 使用。

QQ v2 API 的 content 字段不支持内联渲染原生表情标签，
所以用 Universal 的 Unicode emoji，所有 QQ 客户端都能正常渲染。
"""

from __future__ import annotations

# ── 按情绪分类的常用 Unicode emoji ──
CATEGORIES: dict[str, str] = {
    "开心": "😊😄😁😆🥰😍🤩😎",
    "尴尬": "😅😓😳😬🙈🥲",
    "难过": "😢😭😞😔🥺😩",
    "疑问": "🤔🧐🤨😕😏",
    "搞笑": "😂🤣😝😜🤪😹",
    "鼓励": "💪👍🔥🎉✨🌟❤️",
    "亲密": "🥰😘🤗💕💗😊",
    "招呼": "👋😃🙌🤝💁",
    "日常": "😴🤒😤😈💀👀🗿",
}


def format_prompt_section() -> str:
    """生成供 system prompt 嵌入的 emoji 参考段落。"""
    lines = [
        "# Emoji 使用指南",
        "在回复中自然使用下面这些 Unicode emoji 表达情绪，QQ 上显示没问题：",
    ]
    for cat, emojis in CATEGORIES.items():
        lines.append(f"  【{cat}】{emojis}")
    lines.append("")
    lines.append("不限于上面这些，合适的就可以用。不要滥用，一句 0-1 个就够了。")
    return "\n".join(lines)


PROMPT_REFERENCE = format_prompt_section()
