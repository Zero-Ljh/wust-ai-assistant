"""QQ 消息处理 — 将用户问题送入 RAG 管道并回复。"""

import asyncio
import logging
import re

from rag.retriever import Retriever
from rag.llm import LLMInvoker
from bot.session import SessionManager

logger = logging.getLogger(__name__)


class MessageHandler:
    """消息处理器：接收文本 → RAG 检索 → LLM 生成 → 通过 reply_func 回复。

    不依赖 qg_botsdk 的 Model 类型，通过 reply_func 回调解耦，
    方便测试和替换。
    """

    # 拆条发送的间隔（秒），模拟真人打字
    SPLIT_DELAY = 0.8
    # 单条消息最大字符数，超过则截断
    MAX_SEGMENT_LEN = 150

    def __init__(self):
        self.retriever = Retriever()
        self.llm = LLMInvoker()
        self.sessions = SessionManager()

    async def _query_rag(self, content: str) -> str:
        """RAG 核心流程：检索 → 拼 Prompt → LLM 回答。"""
        try:
            docs = self.retriever.retrieve(content)
            logger.info("RAG 检索到 %d 个相关片段", len(docs))
        except Exception as e:
            logger.error("Chroma 检索失败: %s", e)
            return "抱歉，知识库暂时不可用，请稍后再试 🙏"

        prompt = self.retriever.build_prompt(content, docs)
        logger.info("Prompt 长度: %d 字符", len(prompt))

        try:
            answer = self.llm.ask(prompt)
            logger.info("LLM 回答长度: %d 字符", len(answer))
            # 返回答案和检索到的文档，供会话缓存
            return answer, docs
        except Exception as e:
            logger.error("DeepSeek API 调用失败: %s", e)
            return "抱歉，我现在有点忙不过来，请稍后再试 🙏", []

    async def _query_with_context(self, user_key: str, content: str):
        """带上下文的 RAG 查询：如果是追问，附上历史记录。"""
        # 检查是否在索要源文件
        source_keywords = ("看看原文", "发文件", "原文", "源文件", "原文件",
                           "看看文件", "看看源文件", "看看原文件")
        if any(kw in content for kw in source_keywords):
            session = self.sessions.get_or_create(user_key)
            if session.source_files:
                file_list = "\n".join(f"📄 {f}" for f in session.source_files[:3])
                answer = f"这次回答参考了这些文件：\n{file_list}\n\n发文件功能正在路上，先告诉我你需要哪个文件的详细内容？😊"
                return answer, session.context_docs
            else:
                return "这次回答没有参考特定文件哦，你想了解什么我可以直接说～😊", []

        # 判断是否是追问
        context_block = self.sessions.build_context_prompt(user_key, content)

        if context_block:
            # 追问模式：用原有的检索结果 + 历史对话
            docs = self.sessions.get_or_create(user_key).context_docs
            if docs:
                prompt = context_block + "\n\n【用户本次提问】\n" + content
                logger.info("追问模式，携带 %d 条历史 + %d 个文档",
                            len(self.sessions.get_or_create(user_key).history), len(docs))
                try:
                    answer = self.llm.ask(prompt)
                    return answer, docs
                except Exception as e:
                    logger.error("DeepSeek API 追问失败: %s", e)

            # 没有已有文档，走正常检索
            return await self._query_rag(content)
        else:
            return await self._query_rag(content)

    async def _send_split(self, text: str, reply_func):
        """将长文本拆成多条消息逐条发送，模拟真人聊天。"""
        segments = self._split_text(text)
        for seg in segments:
            await reply_func(content=seg)

    @staticmethod
    def _split_text(text: str) -> list[str]:
        """把文本拆成适合逐条发送的小段。"""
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
        """处理私聊消息。"""
        logger.info("[私聊] %s 提问: %s", user_openid[:8], content[:50])
        answer, docs = await self._query_with_context(user_openid, content)
        self.sessions.add_history(user_openid, "user", content)
        self.sessions.add_history(user_openid, "assistant", answer)
        if docs:
            self.sessions.set_context(user_openid, docs)
        await self._send_split(answer, reply_func)
        return answer

    async def handle_group(self, content: str, group_openid: str, reply_func) -> str:
        """处理群 @消息。"""
        logger.info("[群] %s 提问: %s", group_openid[:8], content[:50])
        answer, docs = await self._query_with_context(group_openid, content)
        self.sessions.add_history(group_openid, "user", content)
        self.sessions.add_history(group_openid, "assistant", answer)
        if docs:
            self.sessions.set_context(group_openid, docs)
        await self._send_split(answer, reply_func)
        return answer

    async def handle_guild(self, content: str, guild_id: str, channel_id: str,
                           reply_func) -> str:
        """处理频道 @消息。"""
        logger.info("[频道] %s/%s 提问: %s", guild_id[:8], channel_id[:8], content[:50])
        user_key = f"{guild_id}:{channel_id}"
        answer, docs = await self._query_with_context(user_key, content)
        self.sessions.add_history(user_key, "user", content)
        self.sessions.add_history(user_key, "assistant", answer)
        if docs:
            self.sessions.set_context(user_key, docs)
        await self._send_split(answer, reply_func)
        return answer
