import chromadb
from chromadb.config import Settings as ChromaSettings

from config.settings import settings


class WustChroma:
    """Chroma 向量数据库封装。"""

    def __init__(self):
        client = chromadb.PersistentClient(
            path=settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = client.get_or_create_collection(
            name=settings.chroma_collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add_texts(self, texts: list[str], metadata: list[dict], ids: list[str],
                  embeddings: list[list[float]] = None):
        """批量添加文本到向量库。"""
        kwargs = {"documents": texts, "metadatas": metadata, "ids": ids}
        if embeddings:
            kwargs["embeddings"] = embeddings
        self.collection.add(**kwargs)

    def search(self, query_emb: list[float], top_k: int = None) -> list[dict]:
        """向量检索，返回 top_k 个结果。"""
        if top_k is None:
            top_k = settings.rag_top_k
        results = self.collection.query(
            query_embeddings=[query_emb],
            n_results=top_k,
        )
        output = []
        for i in range(len(results["documents"][0])):
            output.append({
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            })
        return output

    def count(self) -> int:
        """返回知识库文档数。"""
        return self.collection.count()
