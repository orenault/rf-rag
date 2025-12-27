import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from rf_rag.api.server import app

# Externalized test data
DATA = Path(__file__).resolve().parents[1] / "functionnal" / "data" / "tests"
WORKSPACE_SRC = DATA / "workspace"
EXPECTED = DATA / "expected.json"


def test_tests_endpoint(tmp_path):
    """
    Unit test for /tests endpoint:
    - copies an external workspace (no embedded data),
    - calls /tests?root=<workspace>,
    - compares response with expected.json (dynamic path + lineno patching).
    """

    # --- Prepare temporary workspace ---
    ws = tmp_path / "workspace"
    shutil.copytree(WORKSPACE_SRC, ws)

    # --- Call API ---
    client = TestClient(app)
    response = client.get(f"/tests?root={ws}")

    assert response.status_code == 200
    payload = response.json()

    # DEBUG: Print payload
    print("\n=== PAYLOAD ===")
    print(json.dumps(payload, indent=2))

    # --- Load expected.json ---
    expected_raw = json.loads(EXPECTED.read_text(encoding="utf-8"))

    print("\n=== EXPECTED ===")
    print(json.dumps(expected_raw, indent=2))

    # --- Patch dynamic fields (path + lineno) ---
    patched = []
    for entry in expected_raw:
        real = next(
            tc for tc in payload
            if tc["name"] == entry["name"]
            and tc.get("suite") == entry["suite"]
        )

        item = dict(entry)
        item["path"] = real["path"]
        item["lineno"] = real["lineno"]
        item["documentation"] = real.get("documentation")

        patched.append(item)

    # Stable ordering
    payload_sorted = sorted(payload, key=lambda x: (x.get("suite", "").lower(), x["name"].lower()))
    expected_sorted = sorted(patched, key=lambda x: (x["suite"].lower(), x["name"].lower()))

    assert payload_sorted == expected_sorted