from rag.file_router import FileRouter
from config.prompts.qa_prompt import QA_PROMPT_TEMPLATE
from config.settings import settings


class Retriever:
    """向量检索模式 — Chroma + BGE-M3。"""

    def __init__(self):
        from rag.chroma_client import WustChroma
        from rag.embedder import WustEmbedder
        self.db = WustChroma()
        self.embedder = WustEmbedder()

    def retrieve(self, query: str) -> list[dict]:
        """根据问题检索相关片段。"""
        query_emb = self.embedder.embed(query)
        results = self.db.search(query_emb, top_k=settings.rag_top_k)
        return results

    def build_prompt(self, query: str, context_docs: list[dict]) -> str:
        """将检索结果拼装成给 LLM 的 Prompt。"""
        context_parts = []
        for i, doc in enumerate(context_docs, 1):
            source = doc["metadata"].get("source", "未知来源")
            context_parts.append(f"[{i}] {doc['text']}\n（来源：{source}）")

        context_str = "\n\n".join(context_parts)
        return QA_PROMPT_TEMPLATE.format(context=context_str, question=query)


class LlmFileRetriever:
    """LLM 路由模式 — 用 LLM 选文件，读完整内容。"""

    def __init__(self):
        self.router = FileRouter()

    def retrieve(self, query: str) -> list[dict]:
        """返回多个相关文件的内容（兼容向量检索接口）。"""
        filepaths = self.router.route(query)
        if not filepaths:
            return []

        docs = []
        for fp in filepaths:
            content = self.router.get_file_content(fp)
            if content:
                docs.append({
                    "text": content,
                    "metadata": {"source": fp},
                })
        return docs

    def build_prompt(self, query: str, context_docs: list[dict]) -> str:
        """将多个文件内容拼装成 Prompt。"""
        if not context_docs:
            return QA_PROMPT_TEMPLATE.format(
                context="没有找到相关信息。", question=query
            )

        parts = []
        for i, doc in enumerate(context_docs, 1):
            source = doc["metadata"].get("source", "未知来源")
            content = doc["text"]
            parts.append(
                f"【来源 {i}】{source}\n"
                f"这是我从源文件翻出来的内容，只能用它来回答，不能靠自己知道的信息补充：\n\n"
                f"{content}"
            )

        context_str = "\n\n---\n\n".join(parts)
        return QA_PROMPT_TEMPLATE.format(context=context_str, question=query)
