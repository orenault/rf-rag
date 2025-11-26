from rf_rag.config.paths import ROOT_DIR
from pathlib import Path

def test_root_dir_exists():
    assert ROOT_DIR.exists()
    assert (ROOT_DIR / "pyproject.toml").exists()
