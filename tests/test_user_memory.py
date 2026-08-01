import json
import tempfile
from pathlib import Path

from data.storage import Storage
from bot.user_memory import UserMemory


def _memory(tmp_path):
    db = Storage(str(tmp_path / "m.db"))
    return UserMemory(storage=db)


def test_extract_name_major_grade(tmp_path):
    m = _memory(tmp_path)
    info = m.extract_from_message("k1", "我叫张三，是计算机专业的大二学生")
    assert info["name"] == "张三"
    assert info["major"] == "计算机"
    assert info["grade"] == "大二"


def test_update_and_persist(tmp_path):
    db = Storage(str(tmp_path / "m.db"))
    m1 = UserMemory(storage=db)
    m1.update("k1", {"name": "张三"})
    m2 = UserMemory(storage=db)  # 新实例重新加载
    assert m2.get("k1")["name"] == "张三"


def test_to_prompt_contains_info(tmp_path):
    m = _memory(tmp_path)
    m.update("k1", {"name": "张三", "major": "计算机"})
    prompt = m.to_prompt("k1")
    assert "张三" in prompt
    assert "计算机" in prompt
