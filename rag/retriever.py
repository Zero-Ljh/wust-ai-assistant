"""检索器 — 纯 LLM 路由模式：选文件 → 全文加载（带章节标记）。"""

import logging
from pathlib import Path

from rag.file_router import FileRouter
from rag import file_loader
from config.settings import settings

logger = logging.getLogger(__name__)

KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"


def _safe_knowledge_path(fp: str) -> str | None:
    """解析路径并验证在 knowledge/ 内，防止路径穿越；非法返回 None。"""
    full_path = fp if Path(fp).is_absolute() else str(KNOWLEDGE_ROOT / fp)
    p = Path(full_path).resolve()
    root = KNOWLEDGE_ROOT.resolve()
    try:
        p.relative_to(root)
    except ValueError:
        logger.warning("路径穿越拦截: %s", fp)
        return None
    return str(p)


class LlmFileRetriever:
    """LLM 路由 + 全文加载。

    route() 返回顺序即相关度顺序，docs 保持该顺序（相关文件靠前）。
    """

    def __init__(self):
        self.router = FileRouter()

    def retrieve(self, query: str) -> list[dict]:
        """返回相关文件内容，保持路由相关度顺序。"""
        matched = self.router.route(query)
        if not matched:
            return []

        docs = []
        for item in matched:
            fp = item["path"]
            safe = _safe_knowledge_path(fp)
            if not safe:
                continue
            text, sections = file_loader.load_structured(safe, settings.ultra_long_threshold, read_ref=fp)
            if not text:
                logger.warning("文件读取失败: %s", fp)
                continue
            docs.append({
                "text": text,
                "metadata": {
                    "source": fp,
                    "reason": item.get("reason", ""),
                    "sections": sections,
                },
            })
        return docs

    def read_section(self, source: str, section_title: str) -> str | None:
        """[READ:] 定点读取章节（超长文件分级用）。"""
        full_path = _safe_knowledge_path(source)
        if not full_path:
            return None
        text = load_file_content_plain(full_path)
        if not text:
            return None
        return file_loader.get_section_content(text, section_title)


def load_file_content_plain(filepath: str) -> str | None:
    """读取原始全文（不做结构化）。"""
    from data.loader import load_file_content
    return load_file_content(filepath)
