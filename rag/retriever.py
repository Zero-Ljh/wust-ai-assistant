from rag.chroma_client import WustChroma
from rag.embedder import WustEmbedder
from config.prompts.qa_prompt import QA_PROMPT_TEMPLATE
from config.settings import settings


class Retriever:
    """RAG 检索 + Prompt 拼装。"""

    def __init__(self):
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
