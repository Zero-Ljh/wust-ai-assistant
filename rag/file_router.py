"""LLM 文件路由 — 从知识库中选出最匹配用户问题的源文件。

质量优先：路由输出 JSON（路径+理由），严格校验；失败自动重试；
全部失败走关键词匹配兜底。
"""

import json
import logging
import re
from pathlib import Path

from openai import OpenAI

from config.settings import settings
from data.loader import load_file_content

logger = logging.getLogger(__name__)

INDEX_PATH = Path(__file__).parent.parent / "data" / "file_index.json"
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"

ROUTER_PROMPT = """你是一个文件检索员。根据用户的问题，从以下文件索引中选出所有相关文件。

关键规则：
- 先对准主题（中括号[]里的分类），再匹配文件名和关键词
- 只要跟问题沾边的都选上，不要只挑一个
- 如果用户问题提到了具体的人名、文件名或专有名词，优先精确匹配包含该名词的文件，不要泛选同类文件
- 例如：问"计算机学院保研" → 选[保研推免]里所有带计科院/计算机的文件

输出格式：JSON 数组，每项包含 path 和 reason，例如：
[{"path": "03-教务学业/保研推免/xx.txt", "reason": "包含保研条件"}]
如果没有相关文件，输出：无"""


class FileRouter:
    """用 LLM 选择最匹配用户问题的源文件。"""

    def __init__(self):
        self._index: list[dict] | None = None
        self._client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_api_base,
        )

    @property
    def index(self) -> list[dict]:
        if self._index is None:
            self._load_index()
        return self._index

    def _load_index(self):
        if not INDEX_PATH.exists():
            logger.error("文件索引不存在，请先运行 data/build_index.py")
            self._index = []
            return
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            self._index = json.load(f)
        logger.info("加载文件索引：%d 个源文件", len(self._index))

    def _build_index_text(self) -> str:
        """索引按 category 分组展示，每项带关键词。"""
        groups: dict[str, list[str]] = {}
        for f in self.index:
            g = groups.setdefault(f.get("category", "未分类"), [])
            kws = "、".join(f.get("keywords", [])[:4])
            summary = (f.get("summary") or "")[:60]
            g.append(f"- [{f.get('topic', '')}] {f['path']}（关键词：{kws or '无'}；{summary}）")
        return "\n".join(
            f"## {cat}\n" + "\n".join(lines) for cat, lines in groups.items()
        )

    def _parse_result(self, result: str) -> list[dict]:
        """解析路由输出，过滤索引外路径。"""
        result = (result or "").strip()
        if not result or result == "无":
            return []
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            # 兜底：提取 JSON 数组子串
            m = re.search(r"\[.*\]", result, re.S)
            if not m:
                return []
            try:
                data = json.loads(m.group())
            except json.JSONDecodeError:
                return []

        # 类型守卫：合法 JSON 但非数组（单对象/字符串数组）直接拒绝
        if not isinstance(data, list):
            return []

        valid_paths = {f["path"] for f in self.index}
        out = []
        for item in data:
            # 跳过非 dict 元素，避免 AttributeError 逃出解析函数白烧重试
            if not isinstance(item, dict):
                continue
            p = str(item.get("path", ""))
            if p in valid_paths:
                out.append({"path": p, "reason": str(item.get("reason", ""))})
        return out

    def route(self, question: str) -> list[dict]:
        """根据问题选出相关文件，返回 [{"path", "reason"}]；无匹配返回 []。"""
        if not self.index:
            logger.warning("文件索引为空，无法路由")
            return []

        index_text = self._build_index_text()
        prompt = f"{ROUTER_PROMPT}\n\n## 文件索引\n{index_text}\n\n## 用户问题\n{question}"

        last_error = None
        for attempt in range(2):
            temp = 0.1 if attempt == 0 else 0.0
            try:
                resp = self._client.chat.completions.create(
                    model=settings.deepseek_model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temp,
                    max_tokens=2000,
                )
                result = resp.choices[0].message.content.strip()
                matched = self._parse_result(result)
                if matched:
                    logger.info("LLM 路由选择 %d 个文件", len(matched))
                    return matched
                last_error = f"解析为空: {result[:60]}"
            except Exception as e:
                last_error = str(e)
                logger.warning("路由第 %d 次失败: %s", attempt + 1, e)

        logger.warning("LLM 路由失败（%s），尝试关键词兜底", last_error)
        return [{"path": p, "reason": "关键词兜底"} for p in self._keyword_fallback(question)]

    def _keyword_fallback(self, question: str) -> list[str]:
        """关键词包含匹配兜底。"""
        hits = []
        for f in self.index:
            kws = f.get("keywords", []) + [f.get("topic", ""), f.get("category", "")]
            for kw in kws:
                if kw and kw in question:
                    hits.append(f["path"])
                    break
        return hits[:5]

    def get_file_content(self, filepath: str) -> str | None:
        """读取文件的完整内容（支持相对路径）。"""
        full_path = filepath
        if not Path(filepath).is_absolute():
            full_path = str(KNOWLEDGE_ROOT / filepath)
        return load_file_content(full_path)
