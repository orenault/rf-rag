from rf_rag.standard_libs.snapshots.loader import load_library_snapshot

def test_builtin_snapshot_loads():
    data = load_library_snapshot("BuiltIn")
    assert "keywords" in data
    assert len(data["keywords"]) > 0
