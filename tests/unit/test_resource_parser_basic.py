from pathlib import Path
from textwrap import dedent
from rf_rag.parser.resource_parser import parse_resource_file

DATA = Path(__file__).parent/ "data" / "resources"


def test_basic_settings_and_keywords():
    path = DATA / "basic_settings.resource"
    res = parse_resource_file(path)

    assert res.name == "basic_settings"
    assert res.resources == ["common.resource"]
    assert res.libraries == ["Collections"]

    names = [k.name for k in res.keywords]
    assert names == ["My Keyword", "Another Keyword"]


def test_variables_section_is_ignored_but_does_not_break():
    path = DATA / "variables_section.resource"
    res = parse_resource_file(path)

    assert res.libraries == ["Collections"]
    assert [k.name for k in res.keywords] == ["KW"]
