from typing import Iterable, List

from rf_rag.embeddings.base import Embedder
from rf_rag.index.documents import TestCaseDocument


class TestCaseEmbeddingPipeline:
    """Compute embeddings for test case documents."""

    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def embed(self, documents: Iterable[TestCaseDocument]) -> List[TestCaseDocument]:
        texts = [doc.content for doc in documents]
        vectors = self.embedder.embed(texts)

        embedded_docs: List[TestCaseDocument] = []
        for doc, vector in zip(documents, vectors):
            # Attach embedding dynamically (non-breaking)
            doc.embedding = vector
            embedded_docs.append(doc)

        return embedded_docs
