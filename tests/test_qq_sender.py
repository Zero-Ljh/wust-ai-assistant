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
