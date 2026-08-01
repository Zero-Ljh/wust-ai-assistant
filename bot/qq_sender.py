"""QQ 发送模块 — 文字/图片/文件统一主动发送 + 限速。

从 adapter 拆出，去掉 _first 被动/主动 hack，统一走主动发送 API。
"""

import asyncio
import base64
import ipaddress
import logging
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)


class QqSender:
    """统一发送器（主动发送 + 全局限速）。"""

    def __init__(self, api, target: dict):
        self.api = api
        self.target = target  # {"type": ..., ...}
        self._last_send = None

    async def _throttle(self):
        now = asyncio.get_running_loop().time()
        if self._last_send is None:
            wait = settings.send_interval
        else:
            wait = settings.send_interval - (now - self._last_send)
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_send = asyncio.get_running_loop().time()

    async def send_text(self, content: str):
        await self._throttle()
        t = self.target
        if t["type"] == "private":
            await self.api.send_qq_dm(user_openid=t["user_openid"], content=content)
        elif t["type"] == "group":
            await self.api.send_group_msg(group_openid=t["group_openid"], content=content)
        elif t["type"] == "guild":
            await self.api.send_msg(channel_id=t["channel_id"], content=content)

    async def send_image(self, text: str, image_url: str):
        """下载网络图片（SSRF 防护）→ base64 上传 → 发送。"""
        parsed = urlparse(image_url)
        if parsed.hostname is None:
            await self.send_text(f"{text}\n（图片地址无效）")
            return
        try:
            addrs = socket.getaddrinfo(parsed.hostname, 80)
            resolved_ips = [addr[4][0] for addr in addrs]
        except Exception:
            await self.send_text(f"{text}\n（图片地址无效）")
            return
        for ip_str in resolved_ips:
            try:
                ip = ipaddress.ip_address(ip_str)
                if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                    logger.warning("SSRF 拦截: %s → %s", parsed.hostname, ip_str)
                    await self.send_text(f"{text}\n（图片地址无效）")
                    return
            except ValueError:
                await self.send_text(f"{text}\n（图片地址无效）")
                return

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
                await self.send_text(f"{text}\n（图片下载失败）")
                return
            img_data = img_resp.content
        except Exception as e:
            logger.error("图片下载失败: %s", e)
            await self.send_text(f"{text}\n（图片下载失败）")
            return

        b64 = base64.b64encode(img_data).decode()
        try:
            t = self.target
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
                await self.send_text("频道暂不支持发图")
                return
        except Exception as e:
            logger.error("图片上传到QQ失败: %s", e)
            await self.send_text(f"{text}\n（图片上传失败）")
            return

        file_info = getattr(resp, "data", None) or resp
        if hasattr(file_info, "file_info"):
            file_info = file_info.file_info
        if file_info:
            await self._send_media(text, file_info)
        else:
            await self.send_text(f"{text}\n（图片发送失败）")

    async def send_file(self, text: str, file_path: str):
        """上传并发送本地文件（raw HTTP 方案，保留文件名）。"""
        path = Path(file_path)
        if not path.exists():
            logger.warning("文件不存在: %s", file_path)
            await self.send_text(f"{text}\n（文件没找到: {path.name}）")
            return

        filename = path.name
        ext = path.suffix.lower()
        file_type = 4
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            file_type = 1
        elif ext in (".mp4", ".mov", ".avi"):
            file_type = 2

        try:
            with open(path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
        except Exception as e:
            logger.error("文件读取失败: %s", e)
            await self.send_text(f"{text}\n（文件读取失败）")
            return

        t = self.target
        bot_url = "https://api.sgroup.qq.com"
        session_headers = getattr(getattr(self.api, "_session", None), "_session", None)
        if session_headers is None:
            logger.warning("无法从 SDK 会话获取认证头，文件上传可能失败")
        headers = dict(session_headers.headers) if session_headers else {"Authorization": "QQBot " + ""}
        headers["Content-Type"] = "application/json"

        payload = {
            "file_type": file_type,
            "url": "",
            "srv_send_msg": False,
            "file_data": b64,
            "file_name": filename,
        }
        try:
            if t["type"] == "private":
                file_url = f"{bot_url}/v2/users/{t['user_openid']}/files"
            elif t["type"] == "group":
                file_url = f"{bot_url}/v2/groups/{t['group_openid']}/files"
            else:
                await self.send_text("频道暂不支持发文件")
                return
            async with httpx.AsyncClient() as client:
                resp = await client.post(file_url, json=payload, headers=headers, timeout=30)
                data = resp.json()
        except Exception as e:
            logger.error("文件上传失败: %s", e)
            await self.send_text("文件上传失败了 😅")
            return

        file_info = data.get("file_info") or data.get("data", {}).get("file_info", "")
        if file_info:
            await self._send_media(f"📎 {filename}", file_info)
        else:
            logger.warning("上传未返回 file_info: %s", data)
            await self.send_text("文件发送失败了 😅")

    async def _send_media(self, text: str, file_info: str):
        await self._throttle()
        t = self.target
        try:
            if t["type"] == "private":
                await self.api.send_qq_dm(
                    user_openid=t["user_openid"], content=text, media_file_info=file_info,
                )
            elif t["type"] == "group":
                await self.api.send_group_msg(
                    group_openid=t["group_openid"], content=text, media_file_info=file_info,
                )
        except Exception as e:
            logger.error("媒体发送失败: %s", e, exc_info=True)
            # 回退文案（send_text 自身失败则不再兜底，避免递归）
            try:
                await self.send_text(f"{text}\n（媒体发送失败）")
            except Exception:
                pass
