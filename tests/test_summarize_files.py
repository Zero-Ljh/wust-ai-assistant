import json
from unittest.mock import Mock

from data.summarize_files import _pending_entries, _run_with_persistence, summarize_batch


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


class ScriptedClient:
    """按预设序列依次响应：JSON 字符串（成功）或异常（LLM 失败）。"""

    def __init__(self, *results):
        self._results = list(results)
        self.chat = Mock()
        self.chat.completions.create.side_effect = self._next

    def _next(self, *args, **kwargs):
        result = self._results.pop(0)
        if isinstance(result, Exception):
            raise result
        return FakeResp(result)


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


def test_run_with_persistence_persists_after_each_file(tmp_path):
    entries = [
        {"path": "a.txt", "topic": "t", "summary": "s"},
        {"path": "b.txt", "topic": "t", "summary": "s"},
        {"path": "c.txt", "topic": "t", "summary": "s"},
    ]
    progress = []
    index_path = tmp_path / "file_index.json"
    progress_path = tmp_path / "summarize_progress.json"
    client = ScriptedClient('["成功"]', RuntimeError("LLM 超时"), "不是JSON")

    done = _run_with_persistence(entries, progress, client, index_path, progress_path)

    assert len(done) == 3
    # progress 只记录成功文件，且已写盘
    assert progress == ["a.txt"]
    assert json.loads(progress_path.read_text(encoding="utf-8")) == ["a.txt"]
    # 索引立即写回全部 3 个文件的 keywords（失败为 []，下次运行重试）
    index = json.loads(index_path.read_text(encoding="utf-8"))
    assert [e["keywords"] for e in index] == [["成功"], [], []]


def test_run_with_persistence_resumes_after_partial_run(tmp_path):
    # 模拟上次运行中断：a.txt 已成功（progress + 索引均已落盘），本轮只应处理 b.txt
    entries = [
        {"path": "a.txt", "keywords": ["保研"]},
        {"path": "b.txt", "keywords": []},
    ]
    progress = ["a.txt"]
    index_path = tmp_path / "file_index.json"
    progress_path = tmp_path / "summarize_progress.json"
    client = ScriptedClient('["食堂"]')

    done = _run_with_persistence(entries, progress, client, index_path, progress_path)

    assert [e["path"] for e in done] == ["b.txt"]  # 已完成的文件不重复处理
    assert progress == ["a.txt", "b.txt"]
    assert json.loads(index_path.read_text(encoding="utf-8"))[1]["keywords"] == ["食堂"]
