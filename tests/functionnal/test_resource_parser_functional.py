"""Functional test for the .resource parser.

Ce test peut être exécuté :
- via pytest
- directement via : `python test_resource_parser_functional.py`
"""

from pathlib import Path

from rf_rag.parser.resource_parser import parse_resource_file


def test_resource_parser_functional(tmp_path: Path):
    """Create a small .resource file and ensure the parser behaves correctly."""
    content = """
*** Settings ***
Resource    shared.resource
Library     Collections

*** Keywords ***
Functional KW
    Log    Hello from functional test
"""

    path = tmp_path / "functional.resource"
    path.write_text(content.lstrip("\n"), encoding="utf-8")

    res = parse_resource_file(path)

    assert res.resources == ["shared.resource"]
    assert res.libraries == ["Collections"]
    assert any(k.name == "Functional KW" for k in res.keywords)


# --------------------------------------------
# MODE EXÉCUTABLE DIRECT (python test_xxx.py)
# --------------------------------------------
def _run_manual() -> int:
    print("Running functional .resource parser test manually...\n")

    tmp_dir = Path(".")
    path = tmp_dir / "_resource_parser_demo.resource"
    content = """
*** Settings ***
Resource    demo.resource
Library     BuiltIn

*** Keywords ***
Demo KW
    Log    Demo
"""
    path.write_text(content.lstrip("\n"), encoding="utf-8")

    res = parse_resource_file(path)

    print("Parsed resource:", res.name)
    print("Resources:", res.resources)
    print("Libraries:", res.libraries)
    print("Keywords:", [k.name for k in res.keywords])

    if (
        "demo.resource" in res.resources
        and "BuiltIn" in res.libraries
        and any(k.name == "Demo KW" for k in res.keywords)
    ):
        print("\nFunctional test PASSED.")
        return 0

    print("\nFunctional test FAILED.")
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_run_manual())
