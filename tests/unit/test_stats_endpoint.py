from fastapi.testclient import TestClient
from rf_rag.api.server import create_app


def test_stats_endpoint():
    app = create_app()
    client = TestClient(app)

    resp = client.get("/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "standard_libraries" in data
