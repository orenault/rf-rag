from typing import Iterable, List

from rf_rag.embeddings.base import Embedder
from rf_rag.index.documents import KeywordDocument


class KeywordEmbeddingPipeline:
    """Compute embeddings for keyword documents."""

    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def embed(self, documents: Iterable[KeywordDocument]) -> List[KeywordDocument]:
        batch = list(documents)
        if not batch:
            return []
        vectors = self.embedder.embed([doc.content for doc in batch])
        return [doc.with_embedding(vector) for doc, vector in zip(batch, vectors, strict=True)]
