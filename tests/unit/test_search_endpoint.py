from fastapi.testclient import TestClient
from rf_rag.api.server import create_app

def test_search_endpoint_exists():
    app = create_app()
    client = TestClient(app)

    resp = client.get("/search", params={"q": "log"})
    assert resp.status_code == 200
    payload = resp.json()

    assert "results" in payload
    assert isinstance(payload["results"], list)
