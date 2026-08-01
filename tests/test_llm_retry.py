from unittest.mock import Mock, patch

import pytest

from rag.llm import LLMInvoker, LLMError, LLMRateLimitError, LLMTimeoutError


def _error_status(status):
    # 模拟真实 openai APIError：异常实例自带 .response.status_code
    err = LLMRateLimitError("429")
    err.response = Mock()
    err.response.status_code = status
    return err


def _invoker_with(client):
    inv = LLMInvoker.__new__(LLMInvoker)  # 跳过 OpenAI() 真实构造
    inv.client = client
    inv.model = "test-model"
    return inv


def test_retries_on_rate_limit_then_succeeds():
    client = Mock()
    ok = Mock(choices=[Mock(message=Mock(content="OK"))])
    client.chat.completions.create.side_effect = [
        _error_status(429),
        ok,
    ]
    inv = _invoker_with(client)
    with patch("time.sleep"):
        assert inv.ask_messages([{"role": "user", "content": "hi"}]) == "OK"
    assert client.chat.completions.create.call_count == 2


def test_gives_up_after_max_retries():
    client = Mock()
    client.chat.completions.create.side_effect = _error_status(429)
    inv = _invoker_with(client)
    with patch("time.sleep"), patch("config.settings.settings.llm_max_retries", 2):
        with pytest.raises(LLMError):
            inv.ask_messages([{"role": "user", "content": "hi"}])
    assert client.chat.completions.create.call_count == 2


def test_raises_timeout_error_class():
    err = TimeoutError("超时")
    client = Mock()
    client.chat.completions.create.side_effect = err
    inv = _invoker_with(client)
    with patch("time.sleep"), patch("config.settings.settings.llm_max_retries", 1):
        with pytest.raises(LLMTimeoutError):
            inv.ask_messages([{"role": "user", "content": "hi"}])
