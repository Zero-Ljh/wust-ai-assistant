import asyncio
from unittest.mock import AsyncMock, Mock, patch

from bot.qq_sender import QqSender


def test_send_text_group_active():
    api = Mock()
    api.send_group_msg = AsyncMock()
    s = QqSender(api, {"type": "group", "group_openid": "g1"})
    with patch("bot.qq_sender.asyncio.sleep", new=AsyncMock()) as sleep_mock:
        asyncio.run(s.send_text("hi"))
    api.send_group_msg.assert_called_once()
    sleep_mock.assert_called_once()


def test_send_text_private():
    api = Mock()
    api.send_qq_dm = AsyncMock()
    s = QqSender(api, {"type": "private", "user_openid": "u1"})
    asyncio.run(s.send_text("hi"))
    api.send_qq_dm.assert_called_once()


def test_send_media_fallback_on_error():
    api = Mock()
    api.send_group_msg = AsyncMock(side_effect=RuntimeError("网络错误"))
    s = QqSender(api, {"type": "group", "group_openid": "g1"})
    with patch("bot.qq_sender.asyncio.sleep", new=AsyncMock()):
        asyncio.run(s._send_media("标题", "file_info_123"))
    # 兜底文案发出（send_text → send_group_msg 第二次调用）
    assert api.send_group_msg.call_count == 2
    assert "媒体发送失败" in api.send_group_msg.call_args_list[1].kwargs["content"]
