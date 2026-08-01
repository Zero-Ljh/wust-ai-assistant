"""验收：核心链路不变量。"""

from bot.handlers import MessageHandler
from bot.session import SessionManager
from rag.file_loader import structure_text, build_section_index
from bot.qq_sender import QqSender


def test_message_handler_components_connect():
    h = MessageHandler()
    assert h.retriever is not None
    assert h.llm is not None
    assert h.sessions is not None
    assert h.memory is not None


def test_session_persists_via_sqlite(tmp_path):
    from data.storage import Storage
    db = Storage(str(tmp_path / "a.db"))
    mgr = SessionManager(storage=db)
    mgr.append_history("k", "user", "问题")
    mgr.save_all()
    mgr2 = SessionManager(storage=Storage(str(tmp_path / "a.db")))
    mgr2.load_all()
    assert mgr2.get_or_create("k").history[0]["content"] == "问题"


def test_no_dead_imports():
    import importlib.util
    for mod in ("rag.chroma_client", "rag.embedder", "data.knowledge_builder"):
        assert importlib.util.find_spec(mod) is None
