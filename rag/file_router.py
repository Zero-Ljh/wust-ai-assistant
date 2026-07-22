"""LLM 文件路由 — 从知识库中选出最匹配用户问题的源文件。"""

import json
import logging
from pathlib import Path

from openai import OpenAI

from config.settings import settings
from data.loader import load_file_content

logger = logging.getLogger(__name__)

INDEX_PATH = Path(__file__).parent.parent / "data" / "file_index.json"
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"

# LLM A：文件路由的 System Prompt
ROUTER_PROMPT = """你是一个文件检索员。根据用户的问题，从以下文件索引中选出所有相关文件。

关键规则：
- 先对准主题（中括号[]里的分类），再匹配文件名
- 只要跟问题沾边的都选上，不要只挑一个
- 例如：问"计算机学院保研" → 选[保研推免]里所有带计科院/计算机的文件

输出格式：每行一个文件路径。如果没有任何相关文件，输出：无"""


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
        """将索引格式化为 LLM 友好的文本（全部 256 个文件）。"""
        lines = []
        for f in self.index:
            path = f["path"]
            topic = f["topic"]
            summary = f.get("summary", "")
            lines.append(f"- [{topic}] {path}")
            if summary:
                lines.append(f"  内容：{summary}")
        return "\n".join(lines)

    def route(self, question: str) -> list[str]:
        """根据问题选出所有相关文件路径，返回空列表表示无匹配。"""
        if not self.index:
            logger.warning("文件索引为空，无法路由")
            return []

        index_text = self._build_index_text()
        prompt = f"{ROUTER_PROMPT}\n\n## 文件索引\n{index_text}\n\n## 用户问题\n{question}"

        try:
            resp = self._client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=2000,
            )
            result = resp.choices[0].message.content.strip()

            if not result or result == "无":
                logger.info("LLM 路由未找到匹配文件")
                return []

            # 解析多行输出，每行一个文件路径
            matched = []
            for line in result.split("\n"):
                line = line.strip().strip("-").strip()
                if not line:
                    continue
                for f in self.index:
                    if f["path"] in line or line in f["path"]:
                        matched.append(f["path"])
                        break

            if matched:
                logger.info("LLM 路由选择 %d 个文件: %s", len(matched), [m[:40] for m in matched])
            else:
                logger.warning("LLM 返回索引外路径: %s", result[:80])
            return matched

        except Exception as e:
            logger.error("LLM 路由调用失败：%s", e)
            return []

    def get_file_content(self, filepath: str) -> str | None:
        """读取文件的完整内容（支持相对路径）。"""
        full_path = filepath
        # 如果是相对路径，补全为 knowledge/ 下的绝对路径
        if not Path(filepath).is_absolute():
            full_path = str(KNOWLEDGE_ROOT / filepath)
        return load_file_content(full_path)
