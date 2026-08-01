from unittest.mock import AsyncMock, Mock

from bot.adapter import QQBotAdapter


def test_group_sender_name_resolution():
    adapter = QQBotAdapter(Mock())
    # 通过模块级函数提取昵称，验证回退逻辑
    from bot import adapter as mod

    class Author:
        member_name = "小明"
        member_openid = "op_abcdef123456"

    assert mod._sender_name(Author()) == "小明"

    class Author2:
        member_name = ""
        member_openid = "op_abcdef123456"

    assert mod._sender_name(Author2()) == "op_abc"
