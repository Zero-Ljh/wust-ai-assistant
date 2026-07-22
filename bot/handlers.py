"""QQ 消息处理 — 用 messages 数组构建多轮对话，支持记忆和文件参考。"""

import logging
import re
from pathlib import Path

from rag.retriever import LlmFileRetriever
from rag.llm import LLMInvoker, _SYSTEM_PROMPT
from bot.session import SessionManager
from bot.user_memory import UserMemory

logger = logging.getLogger(__name__)

# 安全限制：只允许发送 knowledge/ 目录下的文件
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".gif"}


def _safe_resolve_path(src_path: str) -> Path | None:
    """安全解析文件路径，防止路径穿越。"""
    p = Path(src_path)
    if not p.is_absolute():
        p = KNOWLEDGE_ROOT / p
    p = p.resolve()  # 解析 .. 和符号链接
    # 检查是否在 knowledge/ 目录下
    knowledge_root = KNOWLEDGE_ROOT.resolve()
    try:
        p.relative_to(knowledge_root)
    except ValueError:
        logger.warning("路径穿越拦截: %s", p)
        return None
    # 检查扩展名
    if p.suffix.lower() not in ALLOWED_EXTENSIONS:
        logger.warning("不允许的文件类型: %s", p.suffix)
        return None
    if not p.exists():
        logger.warning("文件不存在: %s", p)
        return None
    return p


class MessageHandler:
    """消息处理器：用完整 messages 数组构建多轮对话。"""

    MAX_SEGMENT_LEN = 150

    def __init__(self):
        self.retriever = LlmFileRetriever()
        self.llm = LLMInvoker()
        self.sessions = SessionManager()
        self.memory = UserMemory()

    def _detect_topic_shift(self, content: str, session) -> bool:
        """用 LLM 判断：是否是新话题？返回 True 表示需要重新查资料。

        取代之前的 _is_followup() 关键词匹配——让 LLM 自己判断，
        避免"奖学金"跟在"转专业"后面被当成追问。
        """
        if not session.messages:
            return True  # 没有历史 → 新话题

        # 取最近的几条消息作为对话背景
        recent = []
        for m in session.messages[-4:]:
            role = "学弟" if m["role"] == "user" else "学长"
            recent.append(f"{role}: {m['content'][:80]}")
        history = "\n".join(recent)

        prompt = (
            f"【最近对话】\n{history}\n\n"
            f"【最新消息】\n{content}\n\n"
            f"判断这条最新消息是：\n"
            f"A. 同一话题的延续，或闲聊、感谢、告别\n"
            f"B. 全新的问题，需要重新查资料\n"
            f"请直接回答 A 或 B。"
        )

        try:
            resp = self.llm.ask(prompt)
            # 取第一个出现的 A 或 B
            match = re.search(r"[AB]", resp)
            is_new = match and match.group() == "B"
            logger.info("话题检测: new=%s resp=%s", is_new, resp[:40])
            return is_new
        except Exception as e:
            logger.warning("话题检测调用失败，默认重新路由: %s", e)
            return True  # 保底：重新路由

    def _build_new_topic_messages(self, content: str, session=None) -> tuple[list[dict], list[dict]]:
        """为新问题构建 messages 数组。

        关键设计：保留历史 messages 作为完整对话记录，只替换参考信息。
        这样模型能看到自己前面说过什么，不会牛头不对马嘴。
        """
        # 路由时带上对话背景
        routing_query = content
        if session and session.messages:
            last = session.messages[-3:]
            hints = [m["content"][:60] for m in last if m["role"] in ("user", "assistant")]
            routing_query = "[对话] " + " | ".join(hints) + " | [问] " + content

        docs = self.retriever.retrieve(routing_query)

        # 构建新的 user message（把所有参考信息都放进去）
        if docs:
            parts = []
            for i, doc in enumerate(docs, 1):
                source = doc["metadata"].get("source", "未知")
                text = doc["text"]
                parts.append(f"【来源 {i}】{source}\n{text}")
            new_user_msg = (
                f"【参考信息】\n"
                f"以下是我从相关源文件翻出来的内容，只能用它来回答，不能靠自己知道的信息补充：\n\n"
                + "\n\n---\n\n".join(parts) +
                f"\n\n【问题】\n{content}"
            )
        else:
            docs = []
            new_user_msg = content

        # 构建完整 messages：system + 历史对话（不含旧 system）+ 新 user message
        messages = [{"role": "system", "content": _SYSTEM_PROMPT}]

        if session and session.messages:
            # 保留所有历史 user/assistant 消息，让模型看到自己说过什么
            for m in session.messages[1:]:  # 跳过旧的 system
                if m["role"] in ("user", "assistant"):
                    messages.append(m)

        messages.append({"role": "user", "content": new_user_msg})
        return messages, docs

    async def _process(self, user_key: str, content: str, reply_func) -> str:
        """核心处理：构建 messages → 调 LLM → 发回答 → 存记忆 + 用户画像。"""
        session = self.sessions.get_or_create(user_key)

        # 注入用户记忆到 system prompt
        user_info_prompt = self.memory.to_prompt(user_key)

        # 用 LLM 判断是新话题还是同一话题的延续
        is_new_topic = self._detect_topic_shift(content, session)
        if not is_new_topic and session.messages:
            messages = session.messages.copy()
            # 更新第一条 system prompt，注入用户信息
            if user_info_prompt and messages[0]["role"] == "system":
                messages[0]["content"] = _SYSTEM_PROMPT + "\n\n" + user_info_prompt
            messages.append({"role": "user", "content": content})
            docs = session.context_docs
            logger.info("延续话题，保持上下文")
        else:
            messages, docs = self._build_new_topic_messages(content, session)
            # 注入用户信息到 system prompt
            if user_info_prompt and messages[0]["role"] == "system":
                messages[0]["content"] = _SYSTEM_PROMPT + "\n\n" + user_info_prompt
            self.sessions.set_context(user_key, docs)
            logger.info("新话题/路由完成，docs=%d", len(docs))

        image_marker = None  # 初始化图片标记

        # 调 LLM
        try:
            answer = self.llm.ask_messages(messages)
        except Exception as e:
            logger.error("LLM 调用失败: %s", e)
            answer = '抱歉，我这边出了点问题，稍后再试试 😅'

        # 检查 LLM 是否要求发图片 [IMAGE: 关键词]
        image_marker = re.search(r'\[IMAGE:\s*(.+?)\]', answer)
        if image_marker:
            query = image_marker.group(1).strip()
            answer = re.sub(r'\s*\[IMAGE:\s*.+?\]', '', answer)
            logger.info("LLM 触发搜图: %s", query)

        # 检查 LLM 是否要求发文件 [FILE]
        file_marker = bool(re.search(r'\[FILE\]', answer))
        if file_marker:
            answer = re.sub(r'\s*\[FILE\]', '', answer)
            logger.info("LLM 触发发文件")

        # 从用户消息中提取个人信息
        extracted = self.memory.extract_from_message(user_key, content)
        if extracted:
            self.memory.update(user_key, extracted)
            logger.info("从对话中提取到用户信息: %s", extracted)

        # 记录聊过的话题
        first_user_msg = ""
        for m in messages:
            if m["role"] == "user":
                first_user_msg = m["content"]
                break
        # 用用户问题中的关键词作为话题
        topic = content[:30]
        self.memory.add_topic(user_key, topic)

        # 存记忆：追加用户提问和助手回答
        self.sessions.set_messages(user_key, messages + [{"role": "assistant", "content": answer}])

        # 拆条发送文字回答
        await self._send_split(answer, reply_func)

        # 如果有图片/文件请求，在文字之后额外发送
        if image_marker:
            from bot.image_search import search_images
            urls = search_images(query, max_results=1)
            if urls:
                await reply_func(content="", image_url=urls[0])
            else:
                await reply_func(content='没搜到，要不你自己搜搜看 😂')

        if file_marker:
            logger.info("发文件流程: source_files=%s, count=%d", session.source_files[:1] if session.source_files else [], len(session.source_files))
            if not session.source_files:
                # 追问时当前消息可能没有关键词，用历史第一条用户消息路由
                route_query = content
                for m in reversed(session.messages):
                    if m["role"] == "user":
                        first_msg = m["content"]
                        if "【问题】" in first_msg:
                            first_msg = first_msg.split("【问题】")[-1].strip()
                        route_query = first_msg
                        break
                logger.info("重路由查询: %s", route_query[:40])
                docs = self.retriever.retrieve(route_query)
                if docs:
                    self.sessions.set_context(user_key, docs)
            if session.source_files:
                src_path = session.source_files[0]
                safe_path = _safe_resolve_path(src_path)
                logger.info("尝试发文件: path=%s, safe=%s", src_path, safe_path)
                if safe_path:
                    fname = Path(src_path).name
                    await reply_func(content=f"喏，这个是 {fname} 📄", file_path=str(safe_path))
                else:
                    await reply_func(content='这文件发不了，好像有问题 😅')
            else:
                await reply_func(content='翻了一下没找到对应的源文件 😅')

        return answer

    async def _send_split(self, text: str, reply_func):
        segments = self._split_text(text)
        for seg in segments:
            await reply_func(content=seg)

    @staticmethod
    def _split_text(text: str) -> list[str]:
        text = text.strip()
        if not text:
            return []
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        segments = []
        for para in paragraphs:
            if len(para) <= MessageHandler.MAX_SEGMENT_LEN:
                segments.append(para)
            else:
                sentences = re.split(r"(?<=[。！？!?])", para)
                buf = ""
                for sent in sentences:
                    sent = sent.strip()
                    if not sent:
                        continue
                    if len(buf) + len(sent) <= MessageHandler.MAX_SEGMENT_LEN:
                        buf += sent
                    else:
                        if buf:
                            segments.append(buf)
                        buf = sent
                if buf:
                    segments.append(buf)
        return segments

    async def handle_private(self, content: str, user_openid: str, reply_func) -> str:
        logger.info("[私聊] %s 提问: %s", user_openid[:8], content[:50])
        return await self._process(user_openid, content, reply_func)

    async def handle_group(self, content: str, group_openid: str, reply_func) -> str:
        logger.info("[群] %s 提问: %s", group_openid[:8], content[:50])
        return await self._process(group_openid, content, reply_func)

    async def handle_guild(self, content: str, guild_id: str, channel_id: str, reply_func) -> str:
        user_key = f"{guild_id}:{channel_id}"
        logger.info("[频道] %s 提问: %s", user_key[:8], content[:50])
        return await self._process(user_key, content, reply_func)
