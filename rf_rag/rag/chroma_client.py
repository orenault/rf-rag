# rf_rag/rag/chroma_client.py

"""
Chroma client helper for RF-RAG v0.1

- Default: Ephemeral in-memory client (no disk persistence)
- Singleton pattern: same instance returned every time
- Fully compatible with Chroma >= 1.3
"""

from chromadb import EphemeralClient
from chromadb.config import Settings as ChromaSettings

_chroma_client = None


def get_chroma_client():
    """Return a singleton Ephemeral Chroma client."""
    global _chroma_client

    if _chroma_client is None:
        _chroma_client = EphemeralClient(settings=ChromaSettings(anonymized_telemetry=False))

    return _chroma_client
