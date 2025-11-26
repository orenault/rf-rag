# tests/test_ping.py

from fastapi.testclient import TestClient

from rf_rag.api.server import app


def test_ping_endpoint_returns_200_and_payload():
    client = TestClient(app)

    response = client.get("/ping")

    # Statut OK
    assert response.status_code == 200

    data = response.json()

    # Le payload doit contenir au moins un "status"
    assert "status" in data
    assert data["status"] in ("ok", "OK", "healthy")

    # Si tu exposes une version dans /ping, on peut l’asserter aussi
    # On reste souple pour v0.1 : juste vérifier que ce n’est pas vide si présent.
    if "version" in data:
        assert isinstance(data["version"], str)
        assert data["version"].strip() != ""
