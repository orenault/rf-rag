"""Functional test for the .robot parser.

This test can be:
- executed by pytest
- executed directly via: `python test_robot_parser_functional.py`
"""

from pathlib import Path

from rf_rag.parser.robot_parser import parse_robot_file


def test_robot_parser_functional(tmp_path: Path):
    """Create a small .robot file and ensure the parser behaves correctly."""

    content = """
    *** Settings ***
    Resource    shared.resource

    *** Test Cases ***
    Functional Test
        Log    Hello from functional test

    *** Keywords ***
    Func Helper
        Log    Helper
    """

    path = tmp_path / "functional.robot"
    path.write_text(content.lstrip("\n"), encoding="utf-8")

    suite = parse_robot_file(path)

    assert suite.test_cases
    assert any(t.name == "Functional Test" for t in suite.test_cases)

    assert suite.keywords
    assert any(k.name == "Func Helper" for k in suite.keywords)

    assert "shared.resource" in suite.resources


if __name__ == "__main__":  # pragma: no cover
    print("Running functional .robot parser test manually...\n")
    tmp_dir = Path(".")  # For manual run, we create the file in CWD

    path = tmp_dir / "_robot_parser_demo.robot"
    content = """
    *** Settings ***
    Resource    demo.resource

    *** Test Cases ***
    Demo Test
        Log    Demo

    *** Keywords ***
    Demo KW
        Log    KW
    """
    path.write_text(content.lstrip("\n"), encoding="utf-8")

    suite = parse_robot_file(path)

    print("Parsed suite:", suite.name)
    print("Test cases:", [t.name for t in suite.test_cases])
    print("Keywords:", [k.name for k in suite.keywords])
    print("Resources:", suite.resources)

    if suite.test_cases and suite.keywords and "demo.resource" in suite.resources:
        print("\nFunctional test PASSED.")
    else:
        print("\nFunctional test FAILED.")
        raise SystemExit(1)
