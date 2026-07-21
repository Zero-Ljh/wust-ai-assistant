"""知识库构建脚本。
遍历 knowledge/ 下所有话题文件夹，读取一手源文件，分块后存入 Chroma。
"""

import os
import re
import hashlib
from pathlib import Path

from rag.chroma_client import WustChroma
from rag.embedder import WustEmbedder


KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"


def collect_source_files() -> list[dict]:
    """遍历所有话题文件夹，收集所有一手源文件路径。"""
    files = []
    for readme_path in KNOWLEDGE_ROOT.rglob("*/README.md"):
        topic_dir = readme_path.parent
        content = readme_path.read_text(encoding="utf-8")

        # 从原始文件索引表格中提取文件路径
        # 格式: | #1 | 文件名 | 类型 | `相对路径` | 说明 |
        pattern = r"\|\s*#\d+\s*\|.*?\|.*?\|.*?`([^`]+)`\s*\|"
        for match in re.finditer(pattern, content):
            rel_path = match.group(1)
            full_path = topic_dir / rel_path
            if full_path.exists() and full_path.suffix.lower() in (".txt", ".md", ".pdf"):
                files.append({
                    "path": str(full_path),
                    "topic": topic_dir.name,
                    "ext": full_path.suffix.lower(),
                })
    return files


def chunk_text(text: str, chunk_size: int = 512) -> list[str]:
    """按段落分块，每块不超过 chunk_size 字。"""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks = []
    buffer = ""

    for para in paragraphs:
        if len(buffer) + len(para) < chunk_size:
            buffer += "\n" + para if buffer else para
        else:
            if buffer:
                chunks.append(buffer)
            # 单段超长则截断
            while len(para) > chunk_size:
                chunks.append(para[:chunk_size])
                para = para[chunk_size:]
            buffer = para

    if buffer:
        chunks.append(buffer)

    return chunks


def load_file_content(filepath: str) -> str:
    """读取文件内容。"""
    ext = Path(filepath).suffix.lower()

    if ext == ".txt":
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    if ext == ".md":
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        # 去掉 frontmatter
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                content = parts[2]
        return content

    if ext == ".pdf":
        try:
            import fitz
            doc = fitz.open(filepath)
            text = "".join(page.get_text() for page in doc)
            doc.close()
            return text
        except Exception as e:
            print(f"  PDF解析失败 {filepath}: {e}")
            return ""

    return ""


def build_knowledge_base():
    """构建整个知识库。"""
    embedder = WustEmbedder()
    db = WustChroma()

    source_files = collect_source_files()
    print(f"找到 {len(source_files)} 个源文件\n")

    all_texts = []
    all_metadatas = []
    all_ids = []

    for sf in source_files:
        print(f"处理: {sf['topic']}/{Path(sf['path']).name}", end="")
        content = load_file_content(sf["path"])
        if not content:
            print(" → 跳过（空或无法解析）")
            continue

        chunks = chunk_text(content)
        print(f" → {len(chunks)} 个分块")

        for i, chunk in enumerate(chunks):
            doc_id = hashlib.md5(f"{sf['path']}-{i}".encode()).hexdigest()[:12]
            all_texts.append(chunk)
            all_metadatas.append({
                "source": f"{sf['topic']}/{Path(sf['path']).name}",
                "topic": sf["topic"],
                "chunk_index": i,
            })
            all_ids.append(doc_id)

    print(f"\n共 {len(all_texts)} 个文本块，正在向量化...")
    embeddings = embedder.embed_batch(all_texts)

    print("存入 Chroma...")
    db.collection.add(
        documents=all_texts,
        embeddings=embeddings,
        metadatas=all_metadatas,
        ids=all_ids,
    )

    print(f"\n知识库构建完成！共 {db.count()} 条记录。")


if __name__ == "__main__":
    build_knowledge_base()
