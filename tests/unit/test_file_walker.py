from pathlib import Path
from rf_rag.fs.file_walker import scan_workspace, DEFAULT_TYPES


def test_scan_basic(tmp_path):
    # Create fake files
    robot = tmp_path / "suite.robot"
    robot.write_text("*** Test Cases ***")

    resource = tmp_path / "Common.resource"
    resource.write_text("*** Keywords ***")

    lib = tmp_path / "MyLibrary.py"
    lib.write_text("def keyword(): pass")

    # Run scan
    result = scan_workspace(tmp_path)

    assert robot in result["robot"]
    assert resource in result["resource"]
    assert lib in result["python"]


def test_excludes(tmp_path):
    excluded_dir = tmp_path / ".venv"
    excluded_dir.mkdir()
    f = excluded_dir / "ignore.robot"
    f.write_text("ignored")

    result = scan_workspace(tmp_path)

    assert f not in result["robot"]


def test_custom_types(tmp_path):
    x = tmp_path / "custom.ext"
    x.write_text("content")

    custom = {"custom": [".ext"]}

    result = scan_workspace(tmp_path, file_types=custom)

    assert x in result["custom"]
    assert "custom" in result
