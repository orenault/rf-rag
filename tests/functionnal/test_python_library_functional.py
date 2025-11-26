"""
Functional test for Python library discovery.

Allows:
- execution via pytest
- direct execution with: python test_python_library_functional.py
"""

from pathlib import Path
from rf_rag.discovery.python_libs import discover_python_libraries


def run_functional_test():
    print("Running functional Python-library discovery test...\n")

    root = Path(".")
    libs = discover_python_libraries(root)

    print(f"Discovered libraries: {len(libs)}")
    for lib in libs:
        print(f"- {lib['library_name']} ({lib['class_name']} at {lib['path']})")

    if isinstance(libs, list):
        print("\nFunctional test PASSED.")
        return 0

    print("\nFunctional test FAILED.")
    return 1


# Executable mode
if __name__ == "__main__":
    raise SystemExit(run_functional_test())


# Pytest-compatible test
def test_discovery_functional_pytest():
    root = Path(".")
    libs = discover_python_libraries(root)
    assert isinstance(libs, list)
