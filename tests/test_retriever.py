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
        mock_load.side_effect = lambda fp, ultra, read_ref=None: ("【章节 1】第一章 总则\n内容", [{"title": "第一章 总则"}])
        docs = r.retrieve("保研")
        assert [d["metadata"]["source"] for d in docs] == [
            "03-教务学业/保研推免/细则.txt",
            "04-校园生活/食堂/食堂.txt",
        ]
        assert "【章节 1】" in docs[0]["text"]
        assert docs[0]["metadata"]["sections"] == [{"title": "第一章 总则"}]
        # [READ:] 闭环：retrieve 把相对路径作为 read_ref 传给 load_structured
        assert mock_load.call_args_list[0].kwargs["read_ref"] == "03-教务学业/保研推免/细则.txt"


def test_retrieve_skips_missing_files():
    router = Mock()
    router.route.return_value = [{"path": "不存在/文件.txt", "reason": ""}]
    r = LlmFileRetriever()
    r.router = router
    with patch("rag.file_loader.load_structured", return_value=(None, [])):
        assert r.retrieve("x") == []


def test_read_section_returns_content(tmp_path):
    # 真实嵌套文件 + KNOWLEDGE_ROOT 替换为 tmp_path，验证 [READ:] 端到端闭环
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "细则.txt").write_text(
        "第一章 总则\n第一条 本规定适用于全体本科生。\n"
        "第二章 奖学金\n第二条 一等奖学金5000元。\n",
        encoding="utf-8",
    )
    r = LlmFileRetriever()
    with patch("rag.retriever.KNOWLEDGE_ROOT", tmp_path):
        content = r.read_section("a/b/细则.txt", "第二章 奖学金")
    assert content is not None
    assert "一等奖学金5000元" in content
    assert "第一条" not in content


def test_read_section_blocks_traversal():
    r = LlmFileRetriever()
    assert r.read_section("../../etc/passwd", "x") is None
    assert r.read_section("a/../../secret.txt", "x") is None


def test_retrieve_skips_traversal_paths():
    router = Mock()
    router.route.return_value = [{"path": "../secret.txt", "reason": ""}]
    r = LlmFileRetriever()
    r.router = router
    with patch("rag.file_loader.load_structured") as mock_load:
        assert r.retrieve("x") == []
        mock_load.assert_not_called()
