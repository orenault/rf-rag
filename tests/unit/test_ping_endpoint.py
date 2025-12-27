from pathlib import Path
import json
from fastapi.testclient import TestClient

from rf_rag.api.server import app

DATA = Path(__file__).parent / "data" / "ping"


def test_ping_endpoint():
    client = TestClient(app)

    # Appel API
    response = client.get("/ping")
    assert response.status_code == 200

    # Données attendues externalisées
    expected = json.loads((DATA / "expected.json").read_text(encoding="utf-8"))

    assert response.json() == expected
