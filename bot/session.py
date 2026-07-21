"""对话会话管理 — 缓存上下文、检索结果、源文件。"""

import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)


class Session:
    """单个用户的对话会话。"""

    __slots__ = ("history", "context_docs", "source_files", "updated_at")

    def __init__(self):
        self.history: list[dict] = []        # [{"role": "user"|"assistant", "content": str}, ...]
        self.context_docs: list[dict] = []   # 最新一次检索到的 Chroma 片段
        self.source_files: list[str] = []    # 可推送的源文件路径
        self.updated_at: float = time.time()


class SessionManager:
    """会话管理器（内存缓存）。"""

    def __init__(self, max_history: int = 6, ttl: int = 1800):
        self._sessions: dict[str, Session] = {}
        self._max_history = max_history  # 保留最近 N 条消息
        self._ttl = ttl                  # 会话超时（秒），默认 30 分钟

    def get_or_create(self, user_key: str) -> Session:
        """获取或创建用户会话。"""
        now = time.time()
        session = self._sessions.get(user_key)

        # 过期清理
        if session and now - session.updated_at > self._ttl:
            logger.info("会话过期，重置 %s", user_key[:8])
            del self._sessions[user_key]
            session = None

        if not session:
            session = Session()
            self._sessions[user_key] = session

        session.updated_at = now
        return session

    def add_history(self, user_key: str, role: str, content: str):
        """添加一条对话历史。"""
        session = self.get_or_create(user_key)
        session.history.append({"role": role, "content": content})
        # 只保留最近 N 条
        if len(session.history) > self._max_history:
            session.history = session.history[-self._max_history:]

    def set_context(self, user_key: str, docs: list[dict]):
        """保存最新检索结果。"""
        session = self.get_or_create(user_key)
        session.context_docs = docs

        # 提取可推送的源文件路径
        files = set()
        for doc in docs:
            src = doc.get("metadata", {}).get("source", "")
            if src:
                files.add(src)
        session.source_files = list(files)

    def build_context_prompt(self, user_key: str, current_query: str) -> Optional[str]:
        """如果用户是追问（短查询且无新关键词），自动附加上下文。"""
        session = self.get_or_create(user_key)

        # 没有历史记录 → 不是追问
        if not session.history:
            return None

        # 判断是否是追问：查询很短（<15字）且没有明显的新问题关键词
        follow_up_keywords = ("详细", "具体", "还有", "然后", "继续",
                              "还有吗", "再说", "看看", "原文", "文件",
                              "发文件", "展开", "说说")
        is_short = len(current_query) < 15
        has_follow_up = any(kw in current_query for kw in follow_up_keywords)

        if not (is_short or has_follow_up):
            return None

        # 拼装上下文
        lines = ["【以下是之前的对话记录】"]
        for msg in session.history[-4:]:   # 最近 2 轮
            role = "用户" if msg["role"] == "user" else "武小科"
            lines.append(f"{role}: {msg['content']}")

        if session.context_docs:
            lines.append("\n【以下是之前检索到的参考信息，供延续回答】")
            for i, doc in enumerate(session.context_docs[:3], 1):
                source = doc.get("metadata", {}).get("source", "未知")
                lines.append(f"[{i}] {doc.get('text', '')[:200]}\n（来源：{source}）")

        return "\n".join(lines)

    def cleanup(self):
        """清理过期会话。"""
        now = time.time()
        expired = [
            k for k, s in self._sessions.items()
            if now - s.updated_at > self._ttl
        ]
        for k in expired:
            del self._sessions[k]
        if expired:
            logger.info("清理了 %d 个过期会话", len(expired))
