"""更新所有话题文件夹的 README.md，重建文件索引表格。"""

import re
from pathlib import Path

KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"


def build_file_table(topic_dir: Path, root: Path = KNOWLEDGE_ROOT) -> str:
    """扫描话题文件夹，生成原始文件索引表格的 Markdown。"""
    files = []
    for f in sorted(topic_dir.iterdir()):
        if f.name == "README.md" or f.suffix.lower() not in (".txt", ".md", ".pdf", ".docx", ".doc"):
            continue
        # 文件类型
        type_map = {".txt": "文本", ".md": "Markdown", ".pdf": "PDF", ".docx": "Word", ".doc": "Word"}
        ftype = type_map.get(f.suffix.lower(), "其他")
        # 相对路径（用于 build_index.py 解析）
        rel_path = f.relative_to(root).as_posix()
        files.append((f.name, ftype, rel_path))

    if not files:
        return ""

    lines = [
        "## 原始文件索引",
        "",
        "| # | 文件名 | 类型 | 路径 | 说明 |",
        "|---|------|------|------|------|",
    ]
    for i, (name, ftype, path) in enumerate(files, 1):
        lines.append(f"| #{i} | {name} | {ftype} | `{path}` | |")

    return "\n".join(lines)


def get_topic_summary(topic_dir: Path) -> str:
    """提取或生成话题摘要。"""
    readme = topic_dir / "README.md"
    if readme.exists():
        content = readme.read_text(encoding="utf-8")
        # 如果已有 description，保留
        m = re.search(r"description:\s*(.+)", content)
        if m:
            return m.group(1).strip()
        # 取正文第一句
        body = content
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                body = parts[2]
        for line in body.strip().split("\n"):
            line = line.strip()
            if line and not line.startswith("#") and not line.startswith("|"):
                return line[:100]
    return ""


def update_readme(topic_dir: Path):
    """更新话题文件夹的 README.md。"""
    readme = topic_dir / "README.md"
    topic_name = topic_dir.name
    parent_name = topic_dir.parent.name if topic_dir.parent != KNOWLEDGE_ROOT else ""

    # 生成文件索引表
    table = build_file_table(topic_dir)
    if not table:
        return 0

    summary = get_topic_summary(topic_dir)

    if not readme.exists():
        # 创建新的 README.md
        content = f"""---
name: {topic_name}
category: {parent_name}
description: {summary or f"{topic_name}相关文件"}
---

# {topic_name}

> {parent_name} / {topic_name}

{table}
"""
        readme.write_text(content, encoding="utf-8")
        return "新建"

    else:
        content = readme.read_text(encoding="utf-8")

        # 检查是否已有文件索引表
        if "## 原始文件索引" in content:
            # 替换旧的索引表
            old_table_match = re.search(r"## 原始文件索引\n\n.*?(?=\n## |\Z)", content, re.DOTALL)
            if old_table_match:
                content = content.replace(old_table_match.group(0), table)
                readme.write_text(content, encoding="utf-8")
                return "更新"
            return "无变化"
        else:
            # 追加索引表
            content = content.rstrip() + "\n\n" + table + "\n"
            readme.write_text(content, encoding="utf-8")
            return "追加"


def main():
    stats = {"新建": 0, "更新": 0, "追加": 0, "无变化": 0, "跳过": 0}

    for readme_path in KNOWLEDGE_ROOT.rglob("README.md"):
        topic_dir = readme_path.parent
        result = update_readme(topic_dir)
        stats[result] = stats.get(result, 0) + 1

    # 检查没有 README.md 的话题文件夹
    for topic_dir in sorted(KNOWLEDGE_ROOT.rglob("*")):
        if topic_dir == KNOWLEDGE_ROOT:
            continue
        if not topic_dir.is_dir():
            continue
        # 只看有源文件的目录
        has_files = any(
            f.suffix.lower() in (".txt", ".md", ".pdf", ".docx", ".doc")
            for f in topic_dir.iterdir()
        )
        if has_files and not (topic_dir / "README.md").exists():
            result = update_readme(topic_dir)
            stats[result] = stats.get(result, 0) + 1

    print(f"\n=== README.md 更新统计 ===")
    for k, v in sorted(stats.items(), key=lambda x: str(x[0])):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
