from functools import lru_cache
from pathlib import Path

from rf_rag.config.settings import Settings
from rf_rag.embeddings.base import Embedder
from rf_rag.embeddings.dummy import DummyEmbedder


@lru_cache(maxsize=1)
def _load_model(provider: str, directory: Path) -> Embedder:
    if provider == "onnx":
        from rf_rag.embeddings.onnx import LocalMiniLMEmbedder

        return LocalMiniLMEmbedder(directory)
    if provider == "sentence":
        from rf_rag.embeddings.sentence import SentenceTransformerEmbedder

        return SentenceTransformerEmbedder(str(directory))
    raise ValueError(f"Unknown embeddings provider: {provider}")


def create_embedder(settings: Settings) -> Embedder:
    if not settings.SEARCH_ENABLED:
        return DummyEmbedder()

    directory = settings.embeddings_model.expanduser().resolve()
    if not directory.is_dir():
        raise RuntimeError(
            "Local model directory not found. Set RF_RAG_EMBEDDINGS_MODEL "
            "to an existing model directory."
        )
    return _load_model(settings.embeddings_provider, directory)
