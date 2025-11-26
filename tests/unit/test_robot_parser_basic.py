"""Unit tests for the .robot parser (basic cases)."""

from pathlib import Path

from rf_rag.parser.robot_parser import parse_robot_file, RobotSuite


def write_robot(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    # On enlève juste la première ligne vide éventuelle pour garder l'indent tel quel
    path.write_text(content.lstrip("\n"), encoding="utf-8")
    return path


def test_parse_basic_sections(tmp_path: Path):
    content = """
*** Settings ***
Resource    common.resource

*** Test Cases ***
My First Test
    Log    Hello
Second Test
    No Operation

*** Keywords ***
Helper Keyword
    Log    X
"""

    path = write_robot(tmp_path, "example.robot", content)
    suite: RobotSuite = parse_robot_file(path)

    assert suite.name == "example"
    assert suite.path == path

    # Test cases
    assert len(suite.test_cases) == 2
    names = [t.name for t in suite.test_cases]
    assert "My First Test" in names
    assert "Second Test" in names

    # Keywords
    assert len(suite.keywords) == 1
    assert suite.keywords[0].name == "Helper Keyword"

    # Settings
    assert "Resource" in suite.settings
    assert "common.resource" in suite.settings["Resource"]

    # Resources list
    assert "common.resource" in suite.resources


def test_lowercase_headers_and_tasks(tmp_path: Path):
    content = """
*** settings ***
Resource    res1.resource

*** tasks ***
Task One
    Log    X

*** keywords ***
Util KW
    Log    Y
"""

    path = write_robot(tmp_path, "tasks.robot", content)
    suite = parse_robot_file(path)

    # Tasks doivent être mappés sur test_cases
    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "Task One"

    # Keyword toujours parsé
    assert len(suite.keywords) == 1
    assert suite.keywords[0].name == "Util KW"

    # Resource capturée
    assert "res1.resource" in suite.resources


def test_ignores_comments_and_empty_lines(tmp_path: Path):
    content = """
*** Test Cases ***
# This is a comment and should be ignored

Valid Test
    Log    Something

"""

    path = write_robot(tmp_path, "comments.robot", content)
    suite = parse_robot_file(path)

    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "Valid Test"
