from rf_rag.standard_libs.snapshots.loader import fetch_builtin_docs


def test_fetch_builtin_docs_returns_keywords():
    docs = fetch_builtin_docs(rf_version="7.0")

    assert docs, "BuiltIn snapshot should contain at least one keyword"
    assert any(item["name"] == "Log" for item in docs)
