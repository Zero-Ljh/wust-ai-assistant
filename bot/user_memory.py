"""用户记忆 — SQLite 持久化（接口与旧版一致）。

自动从对话中提取名字、专业、年级，注入 System Prompt 实现个性化。
"""

import json
import logging
import re

from data.storage import Storage

logger = logging.getLogger(__name__)


class UserMemory:
    """用户记忆管理器（SQLite 底座，接口兼容旧版）。"""

    def __init__(self, storage: Storage | None = None):
        self._storage = storage or Storage()
        self._data: dict[str, dict] = self._storage.load_user_memory()

    def get(self, user_key: str) -> dict:
        return self._data.get(user_key, {})

    def update(self, user_key: str, info: dict):
        current = dict(self._data.get(user_key, {}))
        current.update(info)
        self._data[user_key] = current
        self._storage.save_user_memory(user_key, current)
        logger.info("用户 %s 信息已更新: %s", user_key[:8], info)

    def add_topic(self, user_key: str, topic: str):
        info = self.get(user_key)
        topics = info.get("topics", [])
        if topic not in topics:
            topics.append(topic)
            if len(topics) > 10:
                topics = topics[-10:]
        self.update(user_key, {"topics": topics})

    def extract_from_message(self, user_key: str, content: str) -> dict:
        """从用户消息中提取个人信息（规则匹配，覆盖常见表达）。"""
        info = {}

        name_patterns = [
            r"(?:我叫|喊我|名字是|姓名|姓)\s*(.{1,6})(?:[，。！？\s!?]|$)",
            r"^我是(.{1,6})(?:[，。！？\s!?]|$)",
            r"(?:叫我|喊我)\s*(.{1,6})(?:吧|就行|好了|哈|～|$|，)",
        ]
        for p in name_patterns:
            m = re.search(p, content)
            if m:
                name = m.group(1).strip()
                if len(name) <= 6 and not any(kw in name for kw in ("专业", "年级", "学校", "计算机", "软件", "不是")):
                    info["name"] = name
                    break

        major_patterns = [
            r"(?:我是|学|读的?)(计算机|软件|智能|网络|人工|信息|电子|通信)(?:专业|工程|科学|技术|学院|系)?",
            r"(计算机|软件|智能|网络|人工|信息|电子|通信)(?:科学与技术|工程|科学|技术|专业)",
        ]
        for p in major_patterns:
            m = re.search(p, content)
            if m:
                info["major"] = m.group(1)

        grade_patterns = [
            r"(20\d{2})级",
            r"大([一二三四])",
        ]
        grade_map = {"一": "1", "二": "2", "三": "3", "四": "4"}
        for p in grade_patterns:
            m = re.search(p, content)
            if m:
                if p == grade_patterns[0]:
                    info["grade"] = m.group(1) + "级"
                else:
                    info["grade"] = "大" + m.group(1)
                break

        return info

    def to_prompt(self, user_key: str) -> str:
        """生成注入 System Prompt 的用户信息文本。"""
        info = self.get(user_key)
        if not info:
            return ""

        parts = []
        if info.get("name"):
            parts.append(f"- 名字：{info['name']}")
        if info.get("major"):
            parts.append(f"- 专业：{info['major']}")
        if info.get("grade"):
            parts.append(f"- 年级：{info['grade']}")

        topics = info.get("topics", [])
        if topics:
            parts.append(f"- 之前聊过：{'、'.join(topics[-3:])}")

        if parts:
            return "# 你正在跟这位同学聊天\n" + "\n".join(parts) + "\n"
        return ""
