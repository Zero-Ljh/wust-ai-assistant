from unittest.mock import Mock, patch

from rag.retriever import LlmFileRetriever


def test_retrieve_returns_docs_with_reason_order(tmp_path):
    router = Mock()
    router.route.return_value = [
        {"path": "03-教务学业/保研推免/细则.txt", "reason": "主要"},
        {"path": "04-校园生活/食堂/食堂.txt", "reason": "次要"},
    ]

    r = LlmFileRetriever()
    r.router = router

    with patch("rag.file_loader.load_structured") as mock_load:
        mock_load.side_effect = lambda fp, ultra: ("【章节 1】第一章 总则\n内容", [{"title": "第一章 总则"}])
        docs = r.retrieve("保研")
        assert [d["metadata"]["source"] for d in docs] == [
            "03-教务学业/保研推免/细则.txt",
            "04-校园生活/食堂/食堂.txt",
        ]
        assert "【章节 1】" in docs[0]["text"]
        assert docs[0]["metadata"]["sections"] == [{"title": "第一章 总则"}]


def test_retrieve_skips_missing_files():
    router = Mock()
    router.route.return_value = [{"path": "不存在/文件.txt", "reason": ""}]
    r = LlmFileRetriever()
    r.router = router
    with patch("rag.file_loader.load_structured", return_value=(None, [])):
        assert r.retrieve("x") == []
