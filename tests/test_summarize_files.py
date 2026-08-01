import json
from unittest.mock import Mock

from data.summarize_files import _pending_entries, summarize_batch


class FakeResp:
    choices = [Mock()]

    def __init__(self, text):
        self.choices[0].message.content = text


class FakeClient:
    def __init__(self, text):
        self._text = text
        self.chat = Mock()
        self.chat.completions.create.return_value = FakeResp(text)

    def create_calls(self):
        return self.chat.completions.create.call_count


def test_summarize_batch_adds_keywords():
    entries = [
        {"path": "03-教务学业/保研推免/细则.txt", "topic": "保研推免", "summary": "推免细则"},
        {"path": "04-校园生活/食堂/食堂介绍.txt", "topic": "食堂", "summary": "食堂分布"},
    ]
    client = FakeClient('["保研", "推免", "成绩排名"]')
    out = summarize_batch(entries, client)
    assert out[0]["keywords"] == ["保研", "推免", "成绩排名"]
    assert out[1]["keywords"] == ["保研", "推免", "成绩排名"]  # mock 固定返回


def test_summarize_batch_handles_bad_json():
    entries = [{"path": "a.txt", "topic": "t", "summary": "s"}]
    client = FakeClient("不是JSON")
    out = summarize_batch(entries, client)
    assert out[0]["keywords"] == []


def test_pending_entries_skips_files_with_keywords():
    entries = [
        {"path": "a.txt", "keywords": ["保研", "推免"]},
        {"path": "b.txt", "keywords": []},
        {"path": "c.txt"},
    ]
    assert _pending_entries(entries, []) == [entries[1], entries[2]]


def test_pending_entries_includes_empty_and_retries_failed():
    entries = [
        {"path": "a.txt", "keywords": []},  # 不在 progress → 待处理
        {"path": "b.txt", "keywords": []},  # 在 progress → 跳过
        {"path": "c.txt"},  # 无 keywords 字段 → 待处理
    ]
    assert _pending_entries(entries, ["b.txt"]) == [entries[0], entries[2]]
