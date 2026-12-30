from typing import Iterable, List

from rf_rag.embeddings.base import Embedder
from rf_rag.index.documents import TestCaseDocument


class TestCaseEmbeddingPipeline:
    """Compute embeddings for test case documents."""

    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def embed(self, documents: Iterable[TestCaseDocument]) -> List[TestCaseDocument]:
        batch = list(documents)
        if not batch:
            return []
        vectors = self.embedder.embed([doc.content for doc in batch])
        return [doc.with_embedding(vector) for doc, vector in zip(batch, vectors, strict=True)]
