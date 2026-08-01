import logging
from unittest.mock import AsyncMock, Mock, patch

import pytest

from bot.handlers import MessageHandler


class _FakeLLM:
    """最小假 LLM：避免真实 API 调用。"""

    def ask(self, prompt):
        return "B"

    def ask_messages(self, messages):
        return "回答"

    def verify_answer(self, question, context, answer):
        return ("PASS", None)


def test_request_id_format():
    req_id = MessageHandler.new_request_id()
    assert req_id.startswith("req-")
    assert len(req_id) == 4 + 6
    assert req_id[4:].isalnum()


@pytest.mark.asyncio
async def test_handle_private_passes_request_id_to_process():
    h = MessageHandler.__new__(MessageHandler)
    h._process = AsyncMock(return_value="回答")
    with patch.object(MessageHandler, "new_request_id", return_value="req-test01"):
        await h.handle_private("hi", "user123", Mock())
    h._process.assert_awaited_once()
    assert h._process.call_args[0][0] == "req-test01"


@pytest.mark.asyncio
async def test_process_logs_request_id(caplog):
    h = MessageHandler.__new__(MessageHandler)
    h.retriever = Mock()
    h.retriever.retrieve = Mock(return_value=[])
    h.llm = _FakeLLM()
    h.sessions = Mock()
    h.memory = Mock()
    h.memory.to_prompt = Mock(return_value="")
    h.memory.extract_from_message = Mock(return_value={})
    h.memory.add_topic = Mock()
    h._detect_topic_shift = Mock(return_value=True)
    h._compress_old_topic = Mock()

    caplog.set_level(logging.INFO, logger="bot.handlers")

    async def reply(content="", file_path="", image_url=""):
        pass

    await h._process("req-test01", "k", "问题", reply)

    assert "收到消息" in caplog.text
    # 至少入口 + 一处内部关键日志带请求 ID（话题检测/路由等）
    assert caplog.text.count("req-test01") >= 2
