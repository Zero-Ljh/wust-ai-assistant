"""对话会话管理 — 存储完整 messages 数组，支持多轮记忆。"""

import logging
import time

logger = logging.getLogger(__name__)


class Session:
    """单个用户的对话会话，存储完整 messages 数组。"""

    __slots__ = ("messages", "context_docs", "source_files", "updated_at")

    def __init__(self):
        self.messages: list[dict] = []       # 完整消息数组 [system, user1, ass1, user2, ass2, ...]
        self.context_docs: list[dict] = []   # 最近一次检索到的 Chroma 片段
        self.source_files: list[str] = []    # 可推送的源文件路径
        self.updated_at: float = time.time()


class SessionManager:
    """会话管理器（内存缓存）。"""

    def __init__(self, ttl: int = 1800):
        self._sessions: dict[str, Session] = {}
        self._ttl = ttl

    def get_or_create(self, user_key: str) -> Session:
        now = time.time()
        session = self._sessions.get(user_key)

        if session and now - session.updated_at > self._ttl:
            logger.info("会话过期，重置 %s", user_key[:8])
            del self._sessions[user_key]
            session = None

        if not session:
            session = Session()
            self._sessions[user_key] = session

        session.updated_at = now
        return session

    def set_messages(self, user_key: str, messages: list[dict]):
        """存储完整的 messages 数组。"""
        session = self.get_or_create(user_key)
        session.messages = messages

    def append_message(self, user_key: str, role: str, content: str):
        """追加一条消息到 messages 数组。"""
        session = self.get_or_create(user_key)
        session.messages.append({"role": role, "content": content})

    def set_context(self, user_key: str, docs: list[dict]):
        session = self.get_or_create(user_key)
        session.context_docs = docs
        files = set()
        for doc in docs:
            src = doc.get("metadata", {}).get("source", "")
            if src:
                files.add(src)
        session.source_files = list(files)

    def cleanup(self):
        now = time.time()
        expired = [k for k, s in self._sessions.items() if now - s.updated_at > self._ttl]
        for k in expired:
            del self._sessions[k]
        if expired:
            logger.info("清理了 %d 个过期会话", len(expired))
