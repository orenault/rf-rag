from rf_rag.standard_libs.snapshots.loader import load_library_snapshot
from rf_rag.standard_libs.converters.builtin import (
    convert_builtin_snapshot_to_documents,
)


def test_convert_builtin_snapshot_to_documents():
    snapshot = load_library_snapshot("BuiltIn", rf_version="7.0")

    docs = convert_builtin_snapshot_to_documents(snapshot)

    assert docs
    assert all(doc.type == "keyword" for doc in docs)
    assert any("Log" in doc.content for doc in docs)
