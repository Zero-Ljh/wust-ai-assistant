from unittest.mock import Mock, patch

from rag.llm import LLMInvoker


class FakeResp:
    def __init__(self, content):
        self.choices = [Mock(message=Mock(content=content))]


def _invoker_with(content):
    inv = LLMInvoker.__new__(LLMInvoker)  # 跳过 OpenAI() 真实构造
    client = Mock()
    client.chat.completions.create.return_value = FakeResp(content)
    inv.client = client
    inv.model = "test-model"
    return inv


def test_verify_pass():
    inv = _invoker_with("PASS")
    status, corrected = inv.verify_answer("保研条件", "文件内容", "回答")
    assert status == "PASS"
    assert corrected is None


def test_verify_fix_returns_corrected():
    inv = _invoker_with("FIX\n修正版回答内容")
    status, corrected = inv.verify_answer("保研条件", "文件内容", "回答")
    assert status == "FIX"
    assert "修正版" in corrected


def test_verify_fail():
    inv = _invoker_with("FAIL")
    status, corrected = inv.verify_answer("保研条件", "文件内容", "回答")
    assert status == "FAIL"
