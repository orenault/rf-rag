from rf_rag.rag.chroma_client import get_chroma_client


def test_chroma_client_singleton():
    c1 = get_chroma_client()
    c2 = get_chroma_client()

    assert c1 is c2
