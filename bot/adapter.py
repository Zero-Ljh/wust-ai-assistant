"""QQ 机器人适配器 — 封装 qg_botsdk 生命周期。"""

import asyncio
import logging

from qg_botsdk import BOT, Model

from config.settings import settings

logger = logging.getLogger(__name__)


def _sender_name(author) -> str:
    """从 QQ 群消息 author 提取昵称；缺失回退 member_openid 前 6 位。"""
    name = getattr(author, "member_name", "") or ""
    if name and name.strip():
        return name.strip()
    oid = getattr(author, "member_openid", "") or ""
    return oid[:6] or "同学"


class _ReplyHelper:
    """多段消息回复助手 — 委托 QqSender 统一主动发送。"""

    def __init__(self, data, api, target: dict):
        from bot.qq_sender import QqSender
        self.sender = QqSender(api, target)

    async def __call__(self, content: str = "", file_path: str = "", image_url: str = ""):
        if file_path:
            await self.sender.send_file(content, file_path)
        elif image_url:
            await self.sender.send_image(content, image_url)
        else:
            await self.sender.send_text(content)


class QQBotAdapter:
    """管理 qg_botsdk 实例的生命周期。

    单条 BOT 实例同时绑定群消息 (bind_group_msg) 和频道消息 (bind_msg)，
    收到消息后分派给 MessageHandler。

    用法:
        adapter = QQBotAdapter(handler)
        await adapter.start()   # 后台运行
        await adapter.stop()    # 优雅关闭
    """

    def __init__(self, handler):
        self.handler = handler
        self._bot = None
        self._task = None

    async def start(self):
        """在后台启动机器人 WebSocket 连接。"""
        if self._bot and self._bot.running:
            logger.warning("机器人已在运行中")
            return

        bot_id = settings.qq_app_id
        bot_token = settings.qq_app_secret

        if not bot_id or not bot_token or bot_id == "your_app_id":
            logger.error("QQ_APP_ID 或 QQ_APP_SECRET 未配置，请检查 .env")
            return

        self._bot = BOT(
            bot_id=bot_id,
            bot_secret=bot_token,  # QQ群机器人用 AppSecret 认证
            is_async=True,       # 异步模式，与 FastAPI 共享事件循环
            is_sandbox=False,
            is_private=False,    # 公域机器人，只响应 @ 消息
        )

        # --- 群消息回调 ---
        @self._bot.bind_group_msg()
        async def on_group_msg(data: Model.GROUP_MESSAGE):
            content = data.treated_msg
            if not content or not isinstance(content, str):
                return

            content = content.strip()
            if not content:
                return

            reply = _ReplyHelper(data, self._bot.api, {
                "type": "group",
                "group_openid": data.group_openid,
            })
            await self.handler.handle_group(
                content=content,
                group_openid=data.group_openid,
                reply_func=reply,
                sender=_sender_name(getattr(data, "author", None)),
            )

        # --- 频道消息回调 ---
        @self._bot.bind_msg()
        async def on_guild_msg(data: Model.MESSAGE):
            content = data.treated_msg
            if not content or not isinstance(content, str):
                return

            content = content.strip()
            if not content:
                return

            reply = _ReplyHelper(data, self._bot.api, {
                "type": "guild",
                "channel_id": data.channel_id,
            })
            await self.handler.handle_guild(
                content=content,
                guild_id=data.guild_id,
                channel_id=data.channel_id,
                reply_func=reply,
            )

        # --- 私聊消息回调（C2C） ---
        @self._bot.bind_friend_msg()
        async def on_private_msg(data: Model.C2C_MESSAGE):
            content = data.treated_msg
            if not content or not isinstance(content, str):
                return

            content = content.strip()
            if not content:
                return

            reply = _ReplyHelper(data, self._bot.api, {
                "type": "private",
                "user_openid": data.author.user_openid,
            })
            await self.handler.handle_private(
                content=content,
                user_openid=data.author.user_openid,
                reply_func=reply,
            )

        self._task = asyncio.create_task(self._run_bot())
        logger.info("QQ 机器人已启动（后台任务）")

    async def _run_bot(self):
        """内部：以非阻塞方式运行 bot。"""
        try:
            self._bot.start(is_blocking=False)
        except Exception as e:
            logger.error("QQ 机器人运行异常: %s", e)

    async def stop(self):
        """优雅关闭机器人。"""
        if self._bot:
            try:
                self._bot.close()
                logger.info("QQ 机器人已关闭")
            except Exception as e:
                logger.warning("关闭机器人时发生异常: %s", e)

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
