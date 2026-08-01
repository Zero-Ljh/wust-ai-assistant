from rag.file_loader import (
    build_section_index, get_section_content, load_structured, structure_text,
)

SAMPLE = """第一章 总则
第一条 本规定适用于全体本科生。
第二章 奖学金
第二条 一等奖学金5000元。
第三条 综合测评排名前30%。
"""


def test_build_section_index():
    idx = build_section_index(SAMPLE)
    assert len(idx) == 2
    assert idx[0]["title"] == "第一章 总则"
    assert idx[1]["title"] == "第二章 奖学金"


def test_get_section_content():
    idx = build_section_index(SAMPLE)
    content = get_section_content(SAMPLE, "第二章 奖学金")
    assert "一等奖学金5000元" in content
    assert "总则" not in content


def test_structure_text_adds_marks():
    out = structure_text(SAMPLE)
    assert "【章节 1】第一章 总则" in out
    assert "【章节 2】第二章 奖学金" in out


def test_load_structured_short_file_full_text(tmp_path):
    fp = tmp_path / "a.txt"
    fp.write_text(SAMPLE, encoding="utf-8")
    text, idx = load_structured(str(fp), ultra_long=50000)
    assert "第一条 本规定适用于全体本科生" in text  # 全文保留
    assert "第二章 奖学金" in text
    assert len(idx) == 2


def test_load_structured_ultra_long_uses_abridged(tmp_path):
    fp = tmp_path / "big.txt"
    fp.write_text(SAMPLE * 20000, encoding="utf-8")  # > 50000 字符
    text, idx = load_structured(str(fp), ultra_long=50000)
    assert "章节清单" in text       # 分级模式：摘要+清单
    assert len(text) < 3000
