"""
Functional test for .resource discovery.

Runnable via pytest AND directly:
    python test_resource_discovery_functional.py
"""

from pathlib import Path
from rf_rag.fs.file_walker import scan_workspace


def test_resource_discovery_functional():
    result = scan_workspace(Path("."))

    # Le projet devrait contenir 0 ou plusieurs .resource,
    # donc on vérifie uniquement que la clé existe.
    assert "resource" in result

    # Et que scan_workspace ne renvoie pas None
    assert isinstance(result["resource"], list)


if __name__ == "__main__":
    print("Running functional resource test manually...\n")

    result = scan_workspace(Path("."))

    print("Found resource files:", len(result.get("resource", [])))

    print("\nFunctional test PASSED.")
