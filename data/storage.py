"""SQLite 存储层 — 会话与用户记忆持久化（标准库 sqlite3，零依赖）。

质量优先 + 可扩展：会话/记忆跨重启保留，为多进程部署打底。
旧 user_memory.json 首次启动自动迁移。
"""

import json
import logging
import sqlite3
import time
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DB = Path(__file__).parent.parent / "session_data" / "wust.db"


class Storage:
    def __init__(self, db_path: str = str(DEFAULT_DB)):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                user_key TEXT PRIMARY KEY,
                summary TEXT,
                history TEXT,
                context_docs TEXT,
                updated_at REAL
            );
            CREATE TABLE IF NOT EXISTS user_memory (
                user_key TEXT PRIMARY KEY,
                info TEXT
            );
            """
        )
        self._conn.commit()

    def close(self):
        self._conn.close()

    # ── sessions ──

    def load_sessions(self) -> dict[str, dict]:
        out = {}
        for row in self._conn.execute("SELECT * FROM sessions"):
            out[row["user_key"]] = {
                "summary": row["summary"],
                "history": json.loads(row["history"]) if row["history"] else [],
                "context_docs": json.loads(row["context_docs"]) if row["context_docs"] else [],
                "updated_at": row["updated_at"],
            }
        return out

    def save_session(self, user_key: str, data: dict):
        self._conn.execute(
            "INSERT OR REPLACE INTO sessions (user_key, summary, history, context_docs, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                user_key,
                data.get("summary"),
                json.dumps(data.get("history", []), ensure_ascii=False),
                json.dumps(data.get("context_docs", []), ensure_ascii=False),
                data.get("updated_at", time.time()),
            ),
        )
        self._conn.commit()

    # ── user_memory ──

    def load_user_memory(self) -> dict[str, dict]:
        out = {}
        for row in self._conn.execute("SELECT * FROM user_memory"):
            out[row["user_key"]] = json.loads(row["info"]) if row["info"] else {}
        return out

    def save_user_memory(self, user_key: str, info: dict):
        # 更新合并：以既有记忆为底，新 info 覆盖/追加字段（测试约定）
        existing = self.load_user_memory().get(user_key, {})
        merged = {**existing, **info}
        self._conn.execute(
            "INSERT OR REPLACE INTO user_memory (user_key, info) VALUES (?, ?)",
            (user_key, json.dumps(merged, ensure_ascii=False)),
        )
        self._conn.commit()

    # ── 迁移 ──

    def migrate_from_json(self, json_path: str | None) -> bool:
        """从旧 user_memory.json 迁移；成功返回 True。"""
        if not json_path or not Path(json_path).exists():
            return False
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return False
            for k, v in data.items():
                if isinstance(v, dict) and v:
                    self.save_user_memory(k, v)
            logger.info("已从 %s 迁移 %d 个用户记忆", json_path, len(data))
            return True
        except Exception as e:
            logger.warning("用户记忆迁移失败: %s", e)
            return False
