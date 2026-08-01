"""对话会话管理 — 净化历史 + 滚动摘要 + 动态消息组装 + SQLite 持久化。

历史只存"问题+回答"（不含参考信息块），参考信息仅注入当前回合；
超预算的最旧部分由滚动摘要承载。
"""

import logging
import time

from data.storage import Storage

logger = logging.getLogger(__name__)

SESSION_TTL = 7 * 24 * 3600  # 7 天
SUMMARY_PROMPT = """将以下对话压缩成 200 字以内的要点摘要（人物、话题、已答/未答的问题、关键决定）。
只输出摘要本身："""


class Session:
    """单个用户的对话会话。"""

    __slots__ = ("history", "summary", "context_docs", "source_files", "updated_at")

    def __init__(self):
        self.history: list[dict] = []       # 净化版 [{role, content, sender, ts}]
        self.summary: str | None = None     # 早期对话滚动摘要
        self.context_docs: list[dict] = []  # 当前话题参考
        self.source_files: list[str] = []   # 可推送源文件
        self.updated_at: float = time.time()


class SessionManager:
    """会话管理器（内存缓存 + SQLite 持久化）。"""

    def __init__(self, storage: Storage | None = None):
        self._sessions: dict[str, Session] = {}
        self._storage = storage or Storage()

    # ── 加载/保存 ──

    def load_all(self):
        for key, data in self._storage.load_sessions().items():
            s = Session()
            s.history = data["history"]
            s.summary = data["summary"]
            s.context_docs = data["context_docs"]
            s.source_files = list({d.get("metadata", {}).get("source", "") for d in s.context_docs if d.get("metadata")})
            s.updated_at = data["updated_at"]
            self._sessions[key] = s
        logger.info("已加载 %d 个会话", len(self._sessions))

    def save_all(self):
        for key, s in self._sessions.items():
            self._storage.save_session(key, {
                "summary": s.summary,
                "history": s.history,
                "context_docs": s.context_docs,
                "updated_at": s.updated_at,
            })

    # ── 基本操作 ──

    def get_or_create(self, user_key: str) -> Session:
        now = time.time()
        session = self._sessions.get(user_key)
        if session and now - session.updated_at > SESSION_TTL:
            logger.info("会话过期，重置 %s", user_key[:8])
            del self._sessions[user_key]
            session = None
        if not session:
            session = Session()
            self._sessions[user_key] = session
        session.updated_at = now
        return session

    def set_context(self, user_key: str, docs: list[dict]):
        session = self.get_or_create(user_key)
        session.context_docs = docs
        files = set()
        for doc in docs:
            src = doc.get("metadata", {}).get("source", "")
            if src:
                files.add(src)
        session.source_files = list(files)

    def append_history(self, user_key: str, role: str, content: str, sender: str | None = None):
        session = self.get_or_create(user_key)
        session.history.append({
            "role": role,
            "content": content,
            "sender": sender,
            "ts": time.time(),
        })

    def set_summary(self, user_key: str, summary: str):
        self.get_or_create(user_key).summary = summary

    # ── 消息组装 ──

    def build_messages(
        self,
        user_key: str,
        new_content: str,
        docs: list[dict],
        user_info_prompt: str,
        max_chars: int,
    ) -> list[dict]:
        """动态组装 messages：system + 画像 + 摘要 + 历史 + 当前回合。"""
        from rag.llm import _SYSTEM_PROMPT

        session = self.get_or_create(user_key)
        system = _SYSTEM_PROMPT + ("\n\n" + user_info_prompt if user_info_prompt else "")
        messages: list[dict] = [{"role": "system", "content": system}]

        if session.summary:
            messages.append({"role": "system", "content": f"# 早期对话摘要\n{session.summary}"})

        # 净化历史：预算内从最近往回取
        budget = max_chars
        kept = []
        for m in reversed(session.history):
            sender_prefix = f"[{m['sender']}] " if m.get("sender") else ""
            text = f"{sender_prefix}{m['content']}"
            if len(text) > budget and kept:
                break
            kept.append({"role": m["role"], "content": text})
            budget -= len(text)
        messages.extend(reversed(kept))

        # 当前回合：参考信息 + 问题
        if docs:
            parts = []
            for i, doc in enumerate(docs, 1):
                source = doc["metadata"].get("source", "未知")
                text = doc["text"]
                parts.append(f"【来源 {i}】{source}\n{text}")
            new_user_msg = (
                f"【参考信息】\n"
                f"以下是我从相关源文件翻出来的内容，只能用它来回答，不能靠自己知道的信息补充：\n\n"
                + "\n\n---\n\n".join(parts) +
                f"\n\n【问题】\n{new_content}"
            )
        else:
            new_user_msg = new_content

        messages.append({"role": "user", "content": new_user_msg})
        return messages

    # ── 清理 ──

    def cleanup(self):
        now = time.time()
        expired = [k for k, s in self._sessions.items() if now - s.updated_at > SESSION_TTL]
        for k in expired:
            del self._sessions[k]
        if expired:
            logger.info("清理了 %d 个过期会话", len(expired))
