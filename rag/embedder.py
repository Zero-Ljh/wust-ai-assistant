import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from sentence_transformers import SentenceTransformer


class WustEmbedder:
    """BGE-M3 文本向量化封装。"""

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self.model = SentenceTransformer(model_name, trust_remote_code=True)

    def embed(self, text: str) -> list[float]:
        """单文本转向量。"""
        emb = self.model.encode(text, normalize_embeddings=True)
        return emb.tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """批量文本转向量。"""
        embs = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
        return [e.tolist() for e in embs]
