import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from rf_rag.api.server import app

BASE_DIR = Path(__file__).resolve().parent
DATA = BASE_DIR / "data" / "keywords"
EXPECTED = DATA / "expected.json"

# Workspace de test réutilisé depuis les tests fonctionnels
WORKSPACE_SRC = (
    BASE_DIR.parent  # tests/
    / "functionnal"
    / "data"
    / "keywords"
    / "workspace"
)


def test_keywords_endpoint(tmp_path: Path):
    """
    Test du endpoint /keywords utilisant les fichiers réels du workspace
    stockés dans tests/functionnal/data/keywords/workspace.

    Le test :
    - copie le workspace dans tmp_path,
    - appelle /keywords?root=<workspace>,
    - compare avec expected.json après patch dynamique (path + lineno).
    """

    # --- Copier workspace fonctionnel ---
    ws = tmp_path / "workspace"
    shutil.copytree(WORKSPACE_SRC, ws)

    # --- Appel API ---
    client = TestClient(app)
    response = client.get(f"/keywords?root={ws}")
    assert response.status_code == 200

    payload = response.json()

    # --- Charger expected.json ---
    expected_raw = json.loads(EXPECTED.read_text(encoding="utf-8"))

    # --- Patch dynamique : path + lineno ---
    patched = []
    for entry in expected_raw:
        # on matche sur le nom du keyword (unique dans ce workspace)
        real = next(item for item in payload if item["name"] == entry["name"])

        item = dict(entry)
        item["path"] = real["path"]
        item["lineno"] = real["lineno"]
        patched.append(item)

    # Tri pour comparaison stable
    payload_sorted = sorted(payload, key=lambda x: x["name"])
    expected_sorted = sorted(patched, key=lambda x: x["name"])

    assert payload_sorted == expected_sorted
