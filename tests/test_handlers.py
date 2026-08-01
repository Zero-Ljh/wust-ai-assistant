from unittest.mock import AsyncMock, Mock, patch

import pytest

from bot.handlers import MessageHandler
from bot.session import SessionManager
from data.storage import Storage


class FakeLLM:
    """mock 主 LLM：按输入内容返回固定回答。"""

    def __init__(self, answers):
        self._answers = list(answers)
        self.calls = []

    def ask(self, prompt):
        self.calls.append(prompt)
        return "B"  # 话题检测默认：新话题

    def ask_messages(self, messages):
        self.calls.append(messages)
        return self._answers.pop(0) if self._answers else "回答"

    def verify_answer(self, question, context, answer):
        return ("PASS", None)


async def test_process_new_topic_flows(tmp_path):
    with patch("bot.handlers.LlmFileRetriever") as RR, \
         patch("bot.handlers.LLMInvoker") as LLM, \
         patch("bot.session.Storage") as _:  # 防止构造污染真实 DB
        RR.return_value = Mock()
        RR.return_value.retrieve = Mock(return_value=[
            {"text": "保研条件：成绩前30%", "metadata": {"source": "细则.txt", "sections": []}},
        ])
        LLM.return_value = FakeLLM(answers=["好的，成绩前30%就行 (｡•̀ᴗ-)✧"])

        h = MessageHandler()
        h.sessions = SessionManager(storage=Storage(str(tmp_path / "s.db")))
        h.memory = Mock()
        h.memory.to_prompt = Mock(return_value="")
        h.memory.extract_from_message = Mock(return_value={})
        h.memory.add_topic = Mock()

        replies = []
        async def reply(content="", file_path="", image_url=""):
            replies.append(content)

        await h._process("req-test", "k1", "保研条件是什么", reply)
        assert "30%" in replies[0]
        # 净化入库：历史只存问题+回答，不含参考信息
        hist = h.sessions.get_or_create("k1").history
        assert hist[0]["content"] == "保研条件是什么"
        assert "参考信息" not in hist[0]["content"]


async def test_process_followup_keeps_context(tmp_path):
    with patch("bot.handlers.LlmFileRetriever") as RR, \
         patch("bot.handlers.LLMInvoker") as LLM, \
         patch("bot.session.Storage") as _:
        RR.return_value = Mock()
        RR.return_value.retrieve = Mock(return_value=[
            {"text": "保研条件：成绩前30%", "metadata": {"source": "细则.txt", "sections": []}},
        ])
        LLM.return_value = FakeLLM(answers=["新话题回答", "延续话题回答"])

        h = MessageHandler()
        h.sessions = SessionManager(storage=Storage(str(tmp_path / "s.db")))
        h.memory = Mock()
        h.memory.to_prompt = Mock(return_value="")
        h.memory.extract_from_message = Mock(return_value={})
        h.memory.add_topic = Mock()

        replies = []
        async def reply(content="", file_path="", image_url=""):
            replies.append(content)

        await h._process("req-test", "k1", "保研条件是什么", reply)

        # 伪造话题检测为延续（A），并预置历史
        h.sessions.append_history("k1", "user", "保研条件是什么")
        h.sessions.append_history("k1", "assistant", "新话题回答")
        with patch.object(h, "_detect_topic_shift", return_value=False):
            await h._process("req-test", "k1", "那需要面试吗", reply)

        # 延续话题复用 context_docs，不重新路由
        assert RR.return_value.retrieve.call_count == 1
        assert "延续话题回答" in replies[1]
