"""扫描 knowledge/ 目录，生成文件索引（JSON），供 LLM 路由使用。"""

import json
import re
from pathlib import Path

KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"
INDEX_OUTPUT = Path(__file__).parent.parent / "data" / "file_index.json"

# 支持的文件扩展名
SUPPORTED_EXTS = {".txt", ".md", ".pdf", ".docx", ".doc"}


def extract_summary_from_file(filepath: Path) -> str:
    """直接从文件内容提取摘要（第一段有效文字）。"""
    try:
        ext = filepath.suffix.lower()
        if ext == ".txt":
            text = filepath.read_text(encoding="utf-8", errors="ignore")
        elif ext == ".md":
            text = filepath.read_text(encoding="utf-8")
            if text.startswith("---"):
                parts = text.split("---", 2)
                if len(parts) >= 3:
                    text = parts[2]
        elif ext == ".pdf":
            import fitz
            doc = fitz.open(filepath)
            text = "".join(page.get_text()[:200] for page in doc)
            doc.close()
        else:
            return ""

        # 取第一段非空、非标题的文字作为摘要
        for line in text.strip().split("\n"):
            line = line.strip()
            if line and not line.startswith("#") and len(line) > 10:
                return line[:120]
        return ""
    except Exception:
        return ""


def collect_source_files() -> list[dict]:
    """遍历所有话题文件夹，收集一手源文件信息。

    增量保留：重建索引时读取旧 data/file_index.json，仍存在的文件保留其
    已有 keywords（不重置），仅新增文件 keywords 为空。
    """
    old_keywords: dict[str, list] = {}
    if INDEX_OUTPUT.exists():
        try:
            old_index = json.loads(INDEX_OUTPUT.read_text(encoding="utf-8"))
            old_keywords = {e["path"]: e.get("keywords", []) for e in old_index}
        except (json.JSONDecodeError, OSError):
            old_keywords = {}

    files = []
    for readme_path in sorted(KNOWLEDGE_ROOT.rglob("README.md")):
        topic_dir = readme_path.parent
        content = readme_path.read_text(encoding="utf-8")

        # 话题名 = 父文件夹名
        topic_name = topic_dir.name

        # 提取大类（如 03-教务学业）
        category = topic_dir.parent.name if topic_dir.parent != KNOWLEDGE_ROOT else ""

        # 从原始文件索引表格中提取文件路径
        pattern = r"\|\s*#\d+\s*\|.*?\|.*?\|.*?`([^`]+)`\s*\|"
        for match in re.finditer(pattern, content):
            rel_path = match.group(1)
            full_path = KNOWLEDGE_ROOT / rel_path
            if full_path.exists() and full_path.suffix.lower() in SUPPORTED_EXTS:
                # 从文件内容提取摘要，代替 README 里的笼统描述
                summary = extract_summary_from_file(full_path)
                files.append({
                    "path": str(rel_path),  # 改为相对路径！
                    "topic": topic_name,
                    "category": category,
                    "summary": summary or topic_name,
                    "keywords": old_keywords.get(rel_path, []),
                })

    return files


def build_index():
    """生成文件索引并写入 JSON。"""
    files = collect_source_files()
    INDEX_OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with open(INDEX_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(files, f, ensure_ascii=False, indent=2)

    print(f"文件索引已生成：{INDEX_OUTPUT}")
    print(f"共 {len(files)} 个有效源文件\n")

    # 按话题统计
    topics = {}
    for f in files:
        t = f["topic"]
        topics[t] = topics.get(t, 0) + 1

    print("=== 按话题分布 ===")
    for t, c in sorted(topics.items(), key=lambda x: -x[1]):
        print(f"  {t}: {c} 个文件")
    print()

    for f in files[:5]:
        print(f"  [{f['topic']}] {Path(f['path']).name} — {f['summary'][:50]}")


if __name__ == "__main__":
    build_index()
