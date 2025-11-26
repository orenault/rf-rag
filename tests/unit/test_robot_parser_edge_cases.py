"""Edge-case unit tests for the .robot parser."""

from pathlib import Path

from rf_rag.parser.robot_parser import parse_robot_file


def write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content.lstrip("\n"), encoding="utf-8")
    return path


def test_header_with_extra_spaces(tmp_path: Path):
    content = """
    ***      Test Cases     ***
    Sample Test
        Log    X
    """
    path = write(tmp_path, "weird_header.robot", content)
    suite = parse_robot_file(path)

    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "Sample Test"


def test_unknown_section_is_ignored(tmp_path: Path):
    content = """
*** Unknown ***
Something
*** Test Cases ***
T1
"""
    path = write(tmp_path, "unknown.robot", content)
    suite = parse_robot_file(path)

    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "T1"


def test_empty_suite_ok(tmp_path: Path):
    content = """
*** Settings ***
# no tests

"""
    path = write(tmp_path, "empty.robot", content)
    suite = parse_robot_file(path)

    assert suite.test_cases == []
    assert suite.keywords == []


def test_test_case_with_leading_spaces(tmp_path: Path):
    content = """
*** Test Cases ***
  MyTest
     Log    X
"""
    path = write(tmp_path, "indent.robot", content)
    suite = parse_robot_file(path)

    # Leading spaces doivent quand même être vus comme un nom de test
    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "MyTest"


def test_two_spaces_min_split(tmp_path: Path):
    content = """
*** Test Cases ***
TestOne    Log    X
"""
    path = write(tmp_path, "row_split.robot", content)
    suite = parse_robot_file(path)

    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "TestOne"


def test_settings_multiple_resources(tmp_path: Path):
    content = """
*** Settings ***
Resource    A.resource
Resource    B.resource

*** Test Cases ***
T1
"""
    path = write(tmp_path, "settings_resources.robot", content)
    suite = parse_robot_file(path)

    assert suite.resources == ["A.resource", "B.resource"]
    assert len(suite.test_cases) == 1
    assert suite.test_cases[0].name == "T1"
