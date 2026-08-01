"""文件加载与结构化 — 全文加载 + 章节标记 + 超长文件分级读取。

质量优先：默认全文加载，仅超长文件（> ultra_long 字符）启用
"摘要 + 章节清单"分级，配合 [READ: 文件名#章节] 定点读取。
"""

import re
from pathlib import Path

from data.loader import load_file_content

# 章节标题行匹配模式（按优先级尝试）
SECTION_PATTERNS = [
    re.compile(r"^#{1,6}\s+.+"),
    re.compile(r"^第[一二三四五六七八九十百\d]+[章节部篇][^\n]{0,40}$"),
    re.compile(r"^[一二三四五六七八九十]+、[^\n]{0,40}$"),
    re.compile(r"^\d+\.\d+(\.\d+)?[\s、.][^\n]{0,40}$"),
]

TITLE_MARK_PREFIX = "【章节 "


def _is_section_title(line: str) -> bool:
    return any(p.match(line.strip()) for p in SECTION_PATTERNS)


def build_section_index(text: str) -> list[dict]:
    """按标题行切分章节，返回 [{title, start, end}]（字符偏移）。"""
    sections = []
    lines = text.splitlines(keepends=True)
    offset = 0
    current = None
    for line in lines:
        if _is_section_title(line):
            if current:
                current["end"] = offset
                sections.append(current)
            current = {"title": line.strip(), "start": offset, "end": len(text)}
        offset += len(line)
    if current:
        current["end"] = len(text)
        sections.append(current)
    return sections


def get_section_content(text: str, section_title: str) -> str | None:
    """按标题取章节内容；标题模糊匹配（包含即可）。"""
    for sec in build_section_index(text):
        if section_title.strip() in sec["title"] or sec["title"] in section_title.strip():
            return text[sec["start"]:sec["end"]]
    return None


def structure_text(text: str) -> str:
    """在章节标题行前插入【章节 N】标记，辅助 LLM 定位（不改内容）。"""
    out = []
    count = 0
    for line in text.splitlines(keepends=True):
        if _is_section_title(line):
            count += 1
            out.append(f"{TITLE_MARK_PREFIX}{count}】{line}")
        else:
            out.append(line)
    return "".join(out)


def load_structured(filepath: str, ultra_long: int, read_ref: str | None = None) -> tuple[str, list[dict]]:
    """加载文件为 LLM 可用文本。

    全文 ≤ ultra_long：结构化（带章节标记）全文 + 完整章节索引。
    超过 ultra_long：返回摘要 + 章节清单（触发 [READ:] 分级读取）。
    read_ref：非 None 时 [READ:] 标记用它（知识库相对路径），否则回退 basename。
    """
    content = load_file_content(filepath) or ""
    if len(content) <= ultra_long:
        return structure_text(content), build_section_index(content)

    if read_ref is None:
        read_ref = Path(filepath).name
    sections = build_section_index(content)
    # 章节清单：去重（保序）+ 截断，避免海量重复标题撑爆摘要
    seen = set()
    unique_titles = [s["title"] for s in sections
                     if not (s["title"] in seen or seen.add(s["title"]))]
    listing_lines = [f"- {t}" for t in unique_titles[:100]]
    if len(unique_titles) > 100:
        listing_lines.append(f"- ……（共 {len(unique_titles)} 个不重复章节，仅列前 100）")
    listing = "\n".join(listing_lines) or "（无章节标题）"
    abridged = (
        f"【超长文件】共 {len(content)} 字符，{len(sections)} 个章节。\n"
        f"摘要（全文开头）：{content[:500]}\n"
        f"章节清单：\n{listing}\n"
        f"如需某章节详细内容，请用 [READ: {read_ref}#章节标题]"
    )
    return abridged, sections
