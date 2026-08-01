import time
from unittest.mock import patch

import pytest

from bot.session import SessionManager


@pytest.fixture(autouse=True)
def _no_real_storage():
    """SessionManager() 默认 Storage() 会创建真实 DB，测试中全部 mock。"""
    with patch("bot.session.Storage"):
        yield


def _mk_session(mgr, key, n_rounds=3):
    s = mgr.get_or_create(key)
    for i in range(n_rounds):
        s.history.append({"role": "user", "content": f"问题{i}", "sender": None, "ts": time.time()})
        s.history.append({"role": "assistant", "content": f"回答{i}", "sender": None, "ts": time.time()})
    return s


def test_append_and_build_messages():
    mgr = SessionManager()
    _mk_session(mgr, "k", 3)
    docs = [{"text": "参考内容", "metadata": {"source": "a.txt", "sections": []}}]
    msgs = mgr.build_messages("k", "新问题", docs, "", max_chars=100000)
    assert msgs[0]["role"] == "system"
    assert msgs[-1]["role"] == "user"
    assert "参考内容" in msgs[-1]["content"]
    assert "新问题" in msgs[-1]["content"]
    assert "问题0" not in msgs[-1]["content"]  # 历史不带入当前回合 content


def test_build_messages_with_history():
    mgr = SessionManager()
    _mk_session(mgr, "k", 1)
    msgs = mgr.build_messages("k", "新问题", [], "", max_chars=100000)
    contents = [m["content"] for m in msgs]
    assert any("问题0" in c for c in contents)   # 历史在中间
    assert any("回答0" in c for c in contents)


def test_build_messages_budget_trims_history():
    mgr = SessionManager()
    _mk_session(mgr, "k", 20)  # 20 轮（每轮约 120 字符 → 历史约 2400 字符）
    msgs = mgr.build_messages("k", "q", [], "", max_chars=500)
    # 预算只约束历史部分（system 和当前回合除外）
    kept = msgs[1:-1]
    total = sum(len(m["content"]) for m in kept)
    assert total <= 500 + 200


def test_set_summary_appears_before_history():
    mgr = SessionManager()
    _mk_session(mgr, "k", 1)
    mgr.set_summary("k", "早期对话摘要")
    msgs = mgr.build_messages("k", "q", [], "", max_chars=100000)
    contents = [m["content"] for m in msgs]
    assert "早期对话摘要" in contents[1]  # 紧随 system(0) 之后、历史之前
