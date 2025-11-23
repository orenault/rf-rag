from rf_rag.rag.chroma_client import get_chroma_client
from chromadb import errors as chroma_errors


def test_chroma_smoke():
    """
    US 23 — Smoke test:
    - get client
    - call list_collections()
    - ensure no exception raised
    """
    client = get_chroma_client()
    assert client is not None

    # Smoke test: list collections
    try:
        cols = client.list_collections()
        assert isinstance(cols, list)
    except chroma_errors.ChromaError as e:
        raise AssertionError(f"Chroma smoke test failed: {e}")
