from pathlib import Path

import chromadb
from chromadb.api import ClientAPI

from rf_rag.config.settings import settings  # noqa: F401  # for future use


def get_chroma_client(persist_directory: str | None = None) -> ClientAPI:
    """
    Create and return a ChromaDB client.

    For v0.1, this is intentionally minimal and does not yet manage
    collections or embeddings — it just ensures we can connect
    and that the dependency is wired correctly.
    """
    if persist_directory is None:
        # For now, use a simple local directory ".chroma" in the project root.
        persist_directory = str(Path(".chroma").absolute())

    client = chromadb.PersistentClient(path=persist_directory)
    return client
