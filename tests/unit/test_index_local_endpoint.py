import json
import shutil
from pathlib import Path
from fastapi.testclient import TestClient

from rf_rag.api.server import app

DATA = Path(__file__).resolve().parents[1] / "functionnal" / "data" / "index_local"
WORKSPACE_SRC = DATA / "workspace"
EXPECTED = DATA / "expected.json"


def test_index_local_endpoint(tmp_path):
    """
    Test /index/local endpoint:
    - uses real workspace files
    - verifies returned indexed documents
    """

    ws = tmp_path / "workspace"
    shutil.copytree(WORKSPACE_SRC, ws)

    client = TestClient(app)
    response = client.post("/index/local", json={"root": str(ws)})  # <== POST avec body JSON

    assert response.status_code == 200
    payload = response.json()

    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))

    # Structural checks only (paths & lineno are dynamic)
    assert "keywords" in payload
    assert "testcases" in payload

    assert len(payload["keywords"]) == len(expected["keywords"])
    assert len(payload["testcases"]) == len(expected["testcases"])

    payload_kw_names = sorted(k["name"] for k in payload["keywords"])
    expected_kw_names = sorted(k["name"] for k in expected["keywords"])

    payload_tc_names = sorted(t["name"] for t in payload["testcases"])
    expected_tc_names = sorted(t["name"] for t in expected["testcases"])

    assert payload_kw_names == expected_kw_names
    assert payload_tc_names == expected_tc_names
