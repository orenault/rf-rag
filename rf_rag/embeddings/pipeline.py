from typing import Iterable, List

from rf_rag.embeddings.base import Embedder
from rf_rag.index.documents import KeywordDocument


class KeywordEmbeddingPipeline:
    """Compute embeddings for keyword documents."""

    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def embed(self, documents: Iterable[KeywordDocument]) -> List[KeywordDocument]:
        texts = [doc.content for doc in documents]
        vectors = self.embedder.embed(texts)

        embedded_docs: List[KeywordDocument] = []
        for doc, vector in zip(documents, vectors):
            embedded_docs.append(doc.with_embedding(vector))

        return embedded_docs
