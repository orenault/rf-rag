import shutil
from pathlib import Path

from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.documents import (
    build_keyword_documents,
    build_testcase_documents,
)


DATA = Path(__file__).parent / "data" / "metadata" / "small"


def _build_small_workspace(tmp_path: Path):
    shutil.copyfile(DATA / "suite.robot", tmp_path / "suite.robot")
    shutil.copyfile(DATA / "mylib.py", tmp_path / "mylib.py")
    return build_workspace_metadata(tmp_path)


def test_keyword_documents_from_metadata(tmp_path: Path):
    meta = _build_small_workspace(tmp_path)
    docs = build_keyword_documents(meta)

    names = [d.name for d in docs]
    assert "KW One" in names
    assert "small_kw" in names


def test_testcase_documents_from_metadata(tmp_path: Path):
    meta = _build_small_workspace(tmp_path)
    docs = build_testcase_documents(meta)

    names = [d.name for d in docs]
    assert "TC One" in names
