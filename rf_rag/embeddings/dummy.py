from typing import List
from rf_rag.embeddings.base import Embedder


class DummyEmbedder(Embedder):
    """Dummy embedder used when embeddings are disabled."""

    def embed(self, texts: List[str]) -> List[List[float]]:
        return [[] for _ in texts]
