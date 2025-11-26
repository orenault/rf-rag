"""
Functional test for the RF-RAG file walker.

This file can be executed:
- via pytest, to integrate with CI and automated testing
- via `python test_file_walker_functional.py` for manual debugging
"""

from pathlib import Path
from rf_rag.fs.file_walker import scan_workspace


# Always use the project root, no matter where pytest is launched
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_file_walker_functional():
    """
    Functional test:
    Run the file walker on the project root and ensure
    it detects at least the project's Python files.
    """
    result = scan_workspace(PROJECT_ROOT)

    # Verify category exists
    assert "python" in result
    assert len(result["python"]) > 0

    # Verify file_walker.py is detected
    assert any(p.name == "file_walker.py" for p in result["python"])


# -------------------------------------------------------
# MODE DIRECT (python test_file_walker_functional.py)
# -------------------------------------------------------
if __name__ == "__main__":
    print("Running functional test manually...\n")

    result = scan_workspace(PROJECT_ROOT)

    found_fw = any(p.name == "file_walker.py" for p in result.get("python", []))

    print("Project root:", PROJECT_ROOT)
    print("Python files found:", len(result.get("python", [])))
    print("Contains file_walker.py:", found_fw)

    if found_fw:
        print("\nFunctional test PASSED.")
    else:
        print("\nFunctional test FAILED.")
        raise SystemExit(1)
