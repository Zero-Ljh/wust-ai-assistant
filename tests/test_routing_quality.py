"""路由质量问题回归测试：文件发送时选择与用户问题最匹配的文件。"""

import pytest

from bot.handlers import _pick_best_file


def test_pick_best_file_prefers_name_match():
    files = ["x/徐冰冰学生个人简介.pdf", "x/赵恒鹏学生个人简介.pdf"]
    assert _pick_best_file(files, "赵恒鹏学长简介") == "x/赵恒鹏学生个人简介.pdf"


def test_pick_best_file_tie_keeps_first():
    files = ["x/赵恒鹏学生个人简介.pdf", "x/赵恒鹏简历.pdf"]
    assert _pick_best_file(files, "赵恒鹏") == files[0]


def test_pick_best_file_all_zero_score_keeps_first():
    files = ["a.pdf", "b.pdf"]
    assert _pick_best_file(files, "不相关的查询词") == "a.pdf"


def test_pick_best_file_empty_fallback():
    assert _pick_best_file([], "随便") is None
