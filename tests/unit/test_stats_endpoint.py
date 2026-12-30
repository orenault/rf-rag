import pytest
from fastapi.testclient import TestClient
from rf_rag.api.server import create_app


def test_stats_endpoint():
    app = create_app()
    client = TestClient(app)

    resp = client.get("/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "standard_libraries" in data



def test_catalogue_is_unchanged_and_opt_in_index_does_not_create_vectors(monkeypatch):
    from rf_rag.rag import search

    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    monkeypatch.setattr(search, "get_chroma_client", lambda: pytest.fail("No index expected"))
    with TestClient(create_app()) as client:
        expected = {"standard_libraries": {"count": 11, "categories": {"core": 7, "external": 4}}}
        assert client.get("/stats").json() == expected
        assert client.get("/stats?index=true").json() == {
            **expected, "index": {"enabled": False, "documents": 0}
        }
