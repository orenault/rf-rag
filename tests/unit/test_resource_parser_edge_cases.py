from pathlib import Path
from rf_rag.parser.resource_parser import parse_resource_file

DATA = Path(__file__).parent / "data" / "resources"


def test_header_with_extra_spaces():
    path = DATA / "weird_header.resource"
    res = parse_resource_file(path)

    assert res.resources == ["A.resource"]
    assert [k.name for k in res.keywords] == ["Sample KW"]


def test_unknown_section_is_ignored():
    path = DATA / "unknown_section.resource"
    res = parse_resource_file(path)

    assert [k.name for k in res.keywords] == ["Bar"]


def test_multiple_resources_and_libraries():
    path = DATA / "settings_multiple.resource"
    res = parse_resource_file(path)

    assert res.resources == ["A.resource", "B.resource"]
    assert res.libraries == ["Collections", "OperatingSystem"]
    assert [k.name for k in res.keywords] == ["KW"]


def test_comment_and_empty_lines_are_ignored():
    path = DATA / "comments.resource"
    res = parse_resource_file(path)

    assert res.resources == ["X.resource"]
    assert [k.name for k in res.keywords] == ["MyKW"]
