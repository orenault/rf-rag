from rf_rag.embeddings.base import Embedder
from rf_rag.embeddings.dummy import DummyEmbedder
from rf_rag.config.settings import Settings


def create_embedder(settings: Settings) -> Embedder:
    if not settings.embeddings_enabled:
        return DummyEmbedder()

    if settings.embeddings_provider == "sentence":
        from rf_rag.embeddings.sentence import SentenceTransformerEmbedder

        if not settings.embeddings_model:
            raise ValueError("embeddings_model must be set")

        return SentenceTransformerEmbedder(settings.embeddings_model)

    raise ValueError(f"Unknown embeddings provider: {settings.embeddings_provider}")
