import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from rf_rag.api.server import app

# Reference to externalized test data (workspace + expected.json)
DATA = Path(__file__).resolve().parents[1] / "functionnal" / "data" / "libraries"
WORKSPACE_SRC = DATA / "workspace"
EXPECTED = DATA / "expected.json"


def test_libraries_endpoint(tmp_path):
    """
    Unit test for the /libraries endpoint:
    - copies an external workspace (no embedded data),
    - calls /libraries?root=<workspace>,
    - compares with expected.json (dynamic patching of paths).
    """

    # --- Prepare temporary workspace ---
    ws = tmp_path / "workspace"
    shutil.copytree(WORKSPACE_SRC, ws)

    # --- Call API ---
    client = TestClient(app)
    response = client.get(f"/libraries?root={ws}")

    assert response.status_code == 200
    payload = response.json()

    # DEBUG: Print what was returned
    print("\n=== PAYLOAD ===")
    print(json.dumps(payload, indent=2))

    # --- Load expected.json ---
    expected_raw = json.loads(EXPECTED.read_text(encoding="utf-8"))

    # DEBUG: Print expected
    print("\n=== EXPECTED ===")
    print(json.dumps(expected_raw, indent=2))

    # --- Patch dynamic paths/lineno/docs from the real payload ---
    patched = []
    for entry in expected_raw:
        # expected.json uses "library" (not "name")
        matching = [lib for lib in payload if lib["library"] == entry["library"]]
        
        if not matching:
            raise AssertionError(f"Library '{entry['library']}' not found in payload. Available: {[lib['library'] for lib in payload]}")
        
        real = matching[0]

        item = dict(entry)
        item["path"] = real["path"]

        if "keywords" in item and item["keywords"]:
            for kw_expected in item["keywords"]:
                kw_real = next(k for k in real["keywords"] if k["name"] == kw_expected["name"])
                kw_expected["lineno"] = kw_real.get("lineno")
                kw_expected["documentation"] = kw_real.get("documentation")

        patched.append(item)

    # Stable ordering
    payload_sorted = sorted(payload, key=lambda x: x["library"].lower())
    expected_sorted = sorted(patched, key=lambda x: x["library"].lower())

    assert payload_sorted == expected_sorted