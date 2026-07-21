"""QQ 机器人适配器 — 封装 qg_botsdk 生命周期。"""

import asyncio
import logging

from qg_botsdk import BOT, Model

from config.settings import settings

logger = logging.getLogger(__name__)


class _ReplyHelper:
    """多段消息回复助手。

    第一条用被动回复（data.reply），后续用主动发送 API，避免 QQ 去重拦截。
    """

    def __init__(self, data, api, target: dict):
        self.data = data
        self.api = api
        self.target = target  # {"type": "private", "user_openid": "xxx"}
        self._first = True

    async def __call__(self, content: str):
        if self._first:
            self._first = False
            await self.data.reply(content=content)
        else:
            await self._send_active(content)
            await asyncio.sleep(0.6)

    async def _send_active(self, content: str):
        t = self.target
        if t["type"] == "private":
            await self.api.send_qq_dm(user_openid=t["user_openid"], content=content)
        elif t["type"] == "group":
            await self.api.send_group_msg(group_openid=t["group_openid"], content=content)
        elif t["type"] == "guild":
            await self.api.send_msg(channel_id=t["channel_id"], content=content)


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
