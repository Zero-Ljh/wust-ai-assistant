"""QQ 机器人适配器 — 封装 qg_botsdk 生命周期。"""

import asyncio
import ipaddress
import logging
import socket
from pathlib import Path
from urllib.parse import urlparse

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
    """多段消息回复助手，支持文字、文件和图片发送。"""

    def __init__(self, data, api, target: dict):
        self.data = data
        self.api = api
        self.target = target
        self._first = True

    async def __call__(self, content: str = "", file_path: str = "", image_url: str = ""):
        """支持三种调用：
        reply_func(content="文字")                    → 发文字
        reply_func(content="标题", file_path="a.pdf") → 发文件
        reply_func(content="标题", image_url="url")   → 发网络图片
        """

        if file_path:
            try:
                await self._send_file(content, file_path)
            except Exception as e:
                logger.error("发文件异常: %s", e, exc_info=True)
            return
        if image_url:
            await self._send_image(content, image_url)
            return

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

    async def _send_image(self, text: str, image_url: str):
        """下载网络图片 → base64 → 上传到 QQ → 发送。

        注意：文本消息可能已经通过 data.reply() 发出去了（_send_split 已消费 _first），
        所以这里所有的回复都用 _send_active() 主动发送，不再使用 data.reply()。
        """
        import httpx, base64

        t = self.target

        # 1. 校验 URL（SSRF 防护）
        parsed = urlparse(image_url)
        if parsed.hostname is None:
            await self._send_active(f"{text}\n（图片地址无效）")
            return
        try:
            addrs = socket.getaddrinfo(parsed.hostname, 80)
            resolved_ips = [addr[4][0] for addr in addrs]
        except Exception:
            await self._send_active(f"{text}\n（图片地址无效）")
            return
        logger.info("图片 URL 解析结果: host=%s ips=%s", parsed.hostname, resolved_ips)
        for ip_str in resolved_ips:
            try:
                ip = ipaddress.ip_address(ip_str)
                if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                    logger.warning("SSRF 拦截: %s → %s (%s)", parsed.hostname, ip_str, "回环" if ip.is_loopback else "内网" if ip.is_private else "链路本地" if ip.is_link_local else "组播" if ip.is_multicast else "未指定")
                    await self._send_active(f"{text}\n（图片地址无效）")
                    return
            except ValueError:
                logger.warning("IP 解析失败: %s", ip_str)
                await self._send_active(f"{text}\n（图片地址无效）")
                return

        # 2. 下载图片（加 Referer 防盗链）
        try:
            img_resp = httpx.get(
                image_url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Referer": f"{parsed.scheme}://{parsed.hostname}/",
                },
                follow_redirects=False,
                timeout=15,
            )
            if img_resp.status_code != 200:
                await self._send_active(f"{text}\n（图片下载失败）")
                return
            img_data = img_resp.content
        except Exception as e:
            logger.error("图片下载失败: %s", e)
            await self._send_active(f"{text}\n（图片下载失败）")
            return

        # 3. base64 编码上传到 QQ
        b64 = base64.b64encode(img_data).decode()
        try:
            if t["type"] == "private":
                resp = await self.api.upload_media(
                    file_type=1, url="", srv_send_msg=False,
                    file_data=b64, user_openid=t["user_openid"],
                )
            elif t["type"] == "group":
                resp = await self.api.upload_media(
                    file_type=1, url="", srv_send_msg=False,
                    file_data=b64, group_openid=t["group_openid"],
                )
            else:
                await self._send_active("频道暂不支持发图")
                return
        except Exception as e:
            logger.error("图片上传到QQ失败: %s", e)
            await self._send_active(f"{text}\n（图片上传失败）")
            return

        # 4. 发送图片（用主动发送，因为 data.reply() 可能已被消费）
        file_info = getattr(resp, "data", None) or resp
        if hasattr(file_info, "file_info"):
            file_info = file_info.file_info
        if file_info:
            try:
                if t["type"] == "private":
                    await self.api.send_qq_dm(
                        user_openid=t["user_openid"],
                        content=text,
                        media_file_info=file_info,
                    )
                elif t["type"] == "group":
                    await self.api.send_group_msg(
                        group_openid=t["group_openid"],
                        content=text,
                        media_file_info=file_info,
                    )
            except Exception as e:
                logger.error("图片发送失败: %s", e)
                await self._send_active(f"{text}\n（图片发送失败）")
        else:
            await self._send_active(f"{text}\n（图片发送失败）")

    async def _send_file(self, text: str, file_path: str):
        """上传并发送本地文件（通过 base64 + 直调 QQ API 传文件名）。"""
        import base64, httpx
        from config.settings import settings

        path = Path(file_path)
        if not path.exists():
            logger.warning("文件不存在: %s", file_path)
            await self._send_active(f"{text}\n（文件没找到: {path.name}）")
            return

        filename = path.name
        ext = path.suffix.lower()
        file_type = 4
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            file_type = 1
        elif ext in (".mp4", ".mov", ".avi"):
            file_type = 2

        # base64 编码
        try:
            with open(path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
        except Exception as e:
            logger.error("文件读取失败: %s", e)
            await self._send_active(f"{text}\n（文件读取失败）")
            return

        t = self.target
        bot_url = "https://api.sgroup.qq.com"

        # 从 SDK 的 session 拿认证头（QQBot access_token）
        session_headers = self.api._session._session.headers
        headers = dict(session_headers)
        headers["Content-Type"] = "application/json"

        # 上传文件（加 file_name 参数让 QQ 保留原名）
        payload = {
            "file_type": file_type,
            "url": "",
            "srv_send_msg": False,
            "file_data": b64,
            "file_name": filename,
        }
        logger.info("_send_file: 开始上传, filename=%s, file_size=%d", filename, len(b64))
        try:
            if t["type"] == "private":
                file_url = f"{bot_url}/v2/users/{t['user_openid']}/files"
            elif t["type"] == "group":
                file_url = f"{bot_url}/v2/groups/{t['group_openid']}/files"
            else:
                await self._send_active("频道暂不支持发文件")
                return

            logger.info("_send_file: 上传 URL=%s, headers_keys=%s", file_url[:50], list(headers.keys()))
            async with httpx.AsyncClient() as client:
                resp = await client.post(file_url, json=payload, headers=headers, timeout=30)
                data = resp.json()
                logger.info("_send_file: QQ API 返回 status=%d, data=%s", resp.status_code, str(data)[:200])
        except Exception as e:
            logger.error("文件上传失败: %s", e)
            await self._send_active('文件上传失败了 😅')
            return

        # 获取 file_info 并发消息
        file_info = data.get("file_info") or data.get("data", {}).get("file_info", "")
        if file_info:
            try:
                if t["type"] == "private":
                    await self.api.send_qq_dm(
                        user_openid=t["user_openid"],
                        content=f"📎 {filename}",
                        media_file_info=file_info,
                    )
                elif t["type"] == "group":
                    await self.api.send_group_msg(
                        group_openid=t["group_openid"],
                        content=f"📎 {filename}",
                        media_file_info=file_info,
                    )
            except Exception as e:
                logger.error("文件发送失败: %s", e)
                await self._send_active('文件发送失败了 😅')
        else:
            logger.warning("上传未返回 file_info: %s", data)
            await self._send_active('文件发送失败了 😅')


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
