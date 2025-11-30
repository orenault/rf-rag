from pathlib import Path
from rf_rag.fs.file_walker import scan_workspace
from rf_rag.discovery.python_libs import discover_python_libraries


def test_discovery_functional_pytest():
    root = Path(".")

    # v0.2.0 : remplacer walk_files() par scan_workspace()
    results = scan_workspace(root)

    python_files = results["python"]

    libs = discover_python_libraries(python_files)

    # Dans la CI, on ne sait pas combien il y en aura, mais on valide juste le type de retour
    assert isinstance(libs, list)
    for lib in libs:
        assert hasattr(lib, "path")
        assert hasattr(lib, "class_name")
        assert hasattr(lib, "keywords")
