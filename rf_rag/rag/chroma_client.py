"""One local Chroma client per configured storage directory."""
from functools import lru_cache
from pathlib import Path

from chromadb import EphemeralClient, PersistentClient
from chromadb.config import Settings as ChromaSettings

from rf_rag.config.settings import settings


@lru_cache(maxsize=1)
def _client(path: Path | None):
    options = ChromaSettings(anonymized_telemetry=False)
    if path is None:
        return EphemeralClient(settings=options)
    return PersistentClient(path=str(path), settings=options)


def get_chroma_client():
    path = settings.chroma_persist_dir
    return _client(path.expanduser().resolve() if path is not None else None)
