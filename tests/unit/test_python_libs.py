import tempfile
from pathlib import Path
from rf_rag.discovery.python_libs import discover_python_libraries


def write(tmpdir: Path, name: str, content: str) -> Path:
    """Helper to create a temporary file."""
    path = tmpdir / name
    path.write_text(content, encoding="utf-8")
    return path


def test_detect_valid_library(tmp_path):
    file = write(
        tmp_path,
        "MyLib.py",
        """
from robot.api.deco import library

@library
class MyLib:
    pass
        """,
    )

    result = discover_python_libraries([file])
    assert len(result) == 1
    assert result[0]["class_name"] == "MyLib"


def test_no_library_if_no_decorator(tmp_path):
    file = write(
        tmp_path,
        "NoLib.py",
        """
class A:
    pass
        """,
    )

    result = discover_python_libraries([file])
    assert result == []


def test_no_library_if_decorator_but_no_class(tmp_path):
    file = write(
        tmp_path,
        "Broken.py",
        """
from robot.api.deco import library

@library
# no class below
        """,
    )

    result = discover_python_libraries([file])
    assert result == []


def test_detect_first_class_only(tmp_path):
    file = write(
        tmp_path,
        "Multi.py",
        """
from robot.api.deco import library

@library
class A:
    pass

class B:
    pass
        """,
    )

    result = discover_python_libraries([file])
    assert len(result) == 1
    assert result[0]["class_name"] == "A"


def test_large_file_is_ignored(tmp_path):
    file = tmp_path / "Big.py"
    file.write_text("x" * (1024 * 1024 + 1))  # > 1MB

    result = discover_python_libraries([file])
    assert result == []
