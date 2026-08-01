import json
import time

from data.storage import Storage


def test_session_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    data = {
        "summary": "聊过保研",
        "history": [{"role": "user", "content": "hi", "sender": None, "ts": time.time()}],
        "context_docs": [{"text": "x", "metadata": {"source": "a.txt"}}],
        "updated_at": time.time(),
    }
    db.save_session("k1", data)
    loaded = db.load_sessions()
    assert loaded["k1"]["summary"] == "聊过保研"
    assert loaded["k1"]["history"][0]["content"] == "hi"
    assert loaded["k1"]["context_docs"][0]["metadata"]["source"] == "a.txt"


def test_user_memory_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.save_user_memory("k1", {"name": "张三", "major": "计算机"})
    loaded = db.load_user_memory()
    assert loaded["k1"]["name"] == "张三"
    # 更新合并
    db.save_user_memory("k1", {"grade": "大二"})
    loaded = db.load_user_memory()
    assert loaded["k1"]["name"] == "张三"
    assert loaded["k1"]["grade"] == "大二"


def test_migrate_from_json(tmp_path):
    src = tmp_path / "user_memory.json"
    src.write_text(json.dumps({"k1": {"name": "李四"}}), encoding="utf-8")
    db = Storage(str(tmp_path / "t.db"))
    assert db.migrate_from_json(str(src)) is True
    assert db.load_user_memory()["k1"]["name"] == "李四"
