import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from rag.file_router import FileRouter


@pytest.fixture(autouse=True)
def _no_openai_construction():
    """FileRouter() 构造真实 OpenAI client 需要 key，测试中全部 mock。"""
    with patch("rag.file_router.OpenAI"):
        yield


def _make_index(tmp_path, entries):
    idx = tmp_path / "file_index.json"
    idx.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return idx


def test_parse_json_result():
    router = FileRouter()
    router._index = [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}]
    result = '[\n  {"path": "a.txt", "reason": "保研细则"}\n]'
    assert router._parse_result(result) == [{"path": "a.txt", "reason": "保研细则"}]


def test_parse_result_rejects_unknown_path():
    router = FileRouter()
    router._index = [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}]
    result = '[{"path": "not-in-index.pdf", "reason": "x"}]'
    assert router._parse_result(result) == []


def test_parse_result_handles_junk():
    router = FileRouter()
    router._index = []
    assert router._parse_result("无") == []
    assert router._parse_result("") == []


def test_parse_result_rejects_non_list_json():
    router = FileRouter()
    router._index = [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}]
    assert router._parse_result('{"path": "a.txt"}') == []
    assert router._parse_result('["a.txt"]') == []


def test_parse_result_skips_non_dict_items():
    router = FileRouter()
    router._index = [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}]
    assert router._parse_result('[{"path": "a.txt", "reason": "r"}, "junk"]') == [{"path": "a.txt", "reason": "r"}]


def test_keyword_fallback():
    router = FileRouter()
    router._index = [
        {"path": "保研.txt", "topic": "保研推免", "category": "c", "summary": "细则", "keywords": ["保研", "排名"]},
        {"path": "食堂.txt", "topic": "食堂", "category": "c", "summary": "分布", "keywords": ["食堂", "餐厅"]},
    ]
    hit = router._keyword_fallback("计算机学院保研名额多少")
    assert hit == ["保研.txt"]


def test_route_retries_on_bad_json(tmp_path):
    from rag import file_router as fr
    fr.INDEX_PATH = _make_index(tmp_path, [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}])

    client = Mock()
    results = ["不是JSON", '[{"path": "a.txt", "reason": "r"}]']
    client.chat.completions.create.side_effect = [
        Mock(choices=[Mock(message=Mock(content=results[0]))]),
        Mock(choices=[Mock(message=Mock(content=results[1]))]),
    ]
    router = FileRouter()
    router._client = client
    out = router.route("保研")
    assert out == [{"path": "a.txt", "reason": "r"}]
    assert client.chat.completions.create.call_count == 2
