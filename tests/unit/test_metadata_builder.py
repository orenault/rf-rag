import shutil
from pathlib import Path

from rf_rag.index.metadata_builder import build_workspace_metadata


DATA = Path(__file__).parent / "data" / "metadata"


def test_build_workspace_metadata(tmp_path: Path):
    # Copy test workspace into tmp
    shutil.copyfile(DATA / "suite.robot", tmp_path / "suite.robot")
    shutil.copyfile(DATA / "common.resource", tmp_path / "common.resource")
    shutil.copyfile(DATA / "mylib.py", tmp_path / "mylib.py")

    meta = build_workspace_metadata(tmp_path)

    # Root
    assert meta.root == tmp_path.resolve()

    # Python libs should detect MyLib
    assert len(meta.python_libraries) == 1
    lib = meta.python_libraries[0]
    assert lib.class_name == "MyLib"
    assert lib.documentation == "Library doc"
    assert len(lib.keywords) == 1
    assert lib.keywords[0].name == "lib_kw"

    # Robot suite
    assert len(meta.robot_suites) == 1

    # Resource file
    assert len(meta.resource_files) == 1
