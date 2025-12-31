from fastapi.testclient import TestClient
from rf_rag.api.server import create_app

def test_context_keyword_endpoint():
    app = create_app()
    client = TestClient(app)
    resp = client.get('/context/keyword', params={'name': 'Log'})
    assert resp.status_code == 200
