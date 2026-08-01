"""QQ 消息处理 — 话题检测 → 路由/延续 → 动态组装 → 回答 → 自检 → 净化入库。"""

import logging
import re
from pathlib import Path

from rag.retriever import LlmFileRetriever
from rag.llm import LLMInvoker
from bot.session import SessionManager, SUMMARY_PROMPT
from bot.user_memory import UserMemory
from config.settings import settings

logger = logging.getLogger(__name__)

# 安全限制：只允许发送 knowledge/ 目录下的文件
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".gif"}


def _pick_best_file(files: list[str], query: str) -> str | None:
    """从候选文件里选与 query 字符重叠度最高的；平局取第一个。"""
    best, best_score = None, -1
    for path in files:
        score = sum(1 for ch in query if ch.isalnum() and not ch.isspace() and ch in path)
        if score > best_score:
            best, best_score = path, score
    return best if best is not None else (files[0] if files else None)


def _safe_resolve_path(src_path: str) -> Path | None:
    """安全解析文件路径，防止路径穿越。"""
    p = Path(src_path)
    if not p.is_absolute():
        p = KNOWLEDGE_ROOT / p
    p = p.resolve()
    knowledge_root = KNOWLEDGE_ROOT.resolve()
    try:
        p.relative_to(knowledge_root)
    except ValueError:
        logger.warning("路径穿越拦截: %s", p)
        return None
    if p.suffix.lower() not in ALLOWED_EXTENSIONS:
        logger.warning("不允许的文件类型: %s", p.suffix)
        return None
    if not p.exists():
        logger.warning("文件不存在: %s", p)
        return None
    return p


class MessageHandler:
    """消息处理器：多轮对话 + 文件参考 + 事实自检。"""

    MAX_SEGMENT_LEN = 150
    HISTORY_EXTRA_ROUNDS = 2  # 话题切换时保留的最近原文轮数

    def __init__(self):
        self.retriever = LlmFileRetriever()
        self.llm = LLMInvoker()
        self.sessions = SessionManager()
        self.memory = UserMemory()
        self.sessions.load_all()  # 重启后恢复历史会话

    @staticmethod
    def new_request_id() -> str:
        import random
        import string
        return "req-" + "".join(random.choices(string.ascii_lowercase + string.digits, k=6))

    # ── 话题检测（独立调用，质量优先） ──

    def _detect_topic_shift(self, req_id: str, content: str, session) -> bool:
        if not session.history:
            return True
        recent = []
        for m in session.history[-4:]:
            role = "学弟" if m["role"] == "user" else "学长"
            text = f"[{m['sender']}] {m['content'][:80]}" if m.get("sender") else m["content"][:80]
            recent.append(f"{role}: {text}")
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
            match = re.search(r"[AB]", resp)
            is_new = match and match.group() == "B"
            logger.info("[%s] 话题检测: new=%s resp=%s", req_id, is_new, (resp or "")[:40])
            return is_new
        except Exception as e:
            logger.warning("[%s] 话题检测调用失败，默认重新路由: %s", req_id, e)
            return True

    # ── 话题压缩 ──

    def _compress_old_topic(self, req_id: str, user_key: str):
        """把旧话题历史压缩为滚动摘要，保留最近 2 轮原文。"""
        session = self.sessions.get_or_create(user_key)
        if not session.history:
            return
        old = session.history[:-self.HISTORY_EXTRA_ROUNDS * 2]
        if not old:
            return
        history_text = "\n".join(
            f"{'学弟' if m['role'] == 'user' else '学长'}: {m['content'][:100]}"
            for m in old
        )
        try:
            summary = self.llm.ask(SUMMARY_PROMPT + "\n" + history_text).strip()
            if summary:
                prev = session.summary
                session.summary = (prev + "\n" + summary) if prev else summary
                session.history = session.history[-self.HISTORY_EXTRA_ROUNDS * 2:]
                logger.info("[%s] 话题切换：旧话题已压缩为摘要", req_id)
        except Exception as e:
            logger.warning("[%s] 话题压缩失败: %s", req_id, e)

    # ── 核心处理 ──

    async def _process(self, req_id: str, user_key: str, content: str, reply_func, sender: str | None = None):
        logger.info("[%s] 收到消息", req_id)
        session = self.sessions.get_or_create(user_key)
        user_info_prompt = self.memory.to_prompt(user_key)

        # 1. 话题检测
        is_new_topic = self._detect_topic_shift(req_id, content, session)
        if is_new_topic:
            self._compress_old_topic(req_id, user_key)

        # 2. 路由 / 延续
        if is_new_topic:
            docs = self.retriever.retrieve(content)
            self.sessions.set_context(user_key, docs)
            logger.info("[%s] 新话题路由完成，docs=%d", req_id, len(docs))
        else:
            docs = session.context_docs
            logger.info("[%s] 延续话题，复用上下文 docs=%d", req_id, len(docs))

        # 3. 动态组装 + 回答
        messages = self.sessions.build_messages(
            user_key, content, docs, user_info_prompt,
            max_chars=settings.max_context_chars,
        )
        try:
            answer = self.llm.ask_messages(messages)
        except Exception as e:
            logger.error("[%s] LLM 调用失败: %s", req_id, e)
            answer = '抱歉，我这边出了点问题，稍后再试试 😅'

        # 4. [READ:] 超长文件分级（最多补 1 轮）
        read_marker = re.search(r"\[READ:\s*(.+?)#(.+?)\]", answer)
        if read_marker:
            answer = re.sub(r"\s*\[READ:[^\]]*\]", "", answer)
            src, sec = read_marker.group(1).strip(), read_marker.group(2).strip()
            sec_content = self.retriever.read_section(src, sec)
            if sec_content:
                messages.append({"role": "user", "content": f"【章节内容】{src} / {sec}\n{sec_content}\n\n请基于以上章节内容重新回答。"})
                try:
                    answer = self.llm.ask_messages(messages)
                except Exception as e:
                    logger.error("[%s] [READ:] 补答失败: %s", req_id, e)

        # 5. 图片/文件标记提取
        image_marker = re.search(r"\[IMAGE:\s*(.+?)\]", answer)
        if image_marker:
            query = image_marker.group(1).strip()
            answer = re.sub(r"\s*\[IMAGE:\s*.+?\]", "", answer)
        file_marker = bool(re.search(r"\[FILE\]", answer))
        if file_marker:
            answer = re.sub(r"\s*\[FILE\]", "", answer)

        # 6. 事实自检（有参考信息才做）
        if docs:
            context_str = "\n\n".join(
                f"【来源 {i}】{d['metadata'].get('source', '')}\n{d['text'][:4000]}"
                for i, d in enumerate(docs, 1)
            )
            try:
                status, corrected = self.llm.verify_answer(content, context_str, answer)
                if status == "FIX" and corrected:
                    logger.info("[%s] 自检修正（verification: fixed）", req_id)
                    answer = corrected
                else:
                    logger.info("[%s] 自检结果: %s", req_id, status)
            except Exception as e:
                logger.warning("[%s] 自检调用失败: %s", req_id, e)

        # 7. 用户信息提取 + 话题记录
        extracted = self.memory.extract_from_message(user_key, content)
        if extracted:
            self.memory.update(user_key, extracted)
        self.memory.add_topic(user_key, content[:30])

        # 8. 净化入库
        self.sessions.append_history(user_key, "user", content, sender=sender)
        self.sessions.append_history(user_key, "assistant", answer, sender=None)
        self.sessions.save_all()

        # 9. 发送
        await self._send_split(answer, reply_func)
        if image_marker:
            from bot.image_search import search_images
            urls = search_images(query, max_results=1)
            if urls:
                await reply_func(content="", image_url=urls[0])
            else:
                await reply_func(content='没搜到，要不你自己搜搜看 😂')

        if file_marker:
            await self._send_file_reply(user_key, content, reply_func)

        return answer

    async def _send_file_reply(self, user_key: str, content: str, reply_func):
        session = self.sessions.get_or_create(user_key)
        if not session.source_files:
            route_query = content
            for m in reversed(session.history):
                if m["role"] == "user":
                    route_query = m["content"]
                    break
            docs = self.retriever.retrieve(route_query)
            if docs:
                self.sessions.set_context(user_key, docs)
        if session.source_files:
            src_path = _pick_best_file(session.source_files, content)
            safe_path = _safe_resolve_path(src_path) if src_path else None
            if safe_path:
                fname = Path(src_path).name
                await reply_func(content=f"喏，这个是 {fname} 📄", file_path=str(safe_path))
            else:
                await reply_func(content='这文件发不了，好像有问题 😅')
        else:
            await reply_func(content='翻了一下没找到对应的源文件 😅')

    async def _send_split(self, text: str, reply_func):
        for seg in self._split_text(text):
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
        req_id = self.new_request_id()
        logger.info("[%s] [私聊] %s 提问: %s", req_id, user_openid[:8], content[:50])
        return await self._process(req_id, user_openid, content, reply_func)

    async def handle_group(self, content: str, group_openid: str, reply_func, sender: str | None = None) -> str:
        req_id = self.new_request_id()
        logger.info("[%s] [群] %s 提问(%s): %s", req_id, group_openid[:8], sender or "?", content[:50])
        return await self._process(req_id, group_openid, content, reply_func, sender=sender)

    async def handle_guild(self, content: str, guild_id: str, channel_id: str, reply_func) -> str:
        user_key = f"{guild_id}:{channel_id}"
        req_id = self.new_request_id()
        logger.info("[%s] [频道] %s 提问: %s", req_id, user_key[:8], content[:50])
        return await self._process(req_id, user_key, content, reply_func)
