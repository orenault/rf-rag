"""Display positions must not change the resolved calls or their source lines."""
import json

from fastapi.testclient import TestClient
import pytest

from rf_rag.analysis.catalog import from_json, save
from rf_rag.analysis.graph import analyze
from rf_rag.analysis.graph_layout import graph_layouts
from rf_rag.analysis.insights import neighborhood
from rf_rag.analysis.knowledge import Knowledge
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

LOGIN = """*** Settings ***
Library    SeleniumLibrary
Test Setup    Open Login Page Using Chrome Browser
Test Teardown    Close Browser
*** Test Cases ***
Valid Login
    GIVEN Login Page Opened
    WHEN Input Username And Password    user    pass
    THEN Home Page Opened
Invalid Login
    [Template]    Login with Invalid Credentials
    user    wrong
    wrong    pass
    wrong    wrong
*** Keywords ***
Login with Invalid Credentials
    [Arguments]    ${user}    ${password}
    Given Login Page Opened
    When Input Username And Password    ${user}    ${password}
    Then Home Page Opened
Open Login Page Using Chrome Browser
    Open Browser
    Login Page Opened
Login Page Opened
    Wait Until Element Is Visible
Input Username And Password
    [Arguments]    ${user}    ${password}
    Input Username
    Input Pass
Input Username
    Write Field
Input Pass
    Write Field
Write Field
    Input Text
Home Page Opened
    Wait Until Element Is Visible
"""


@pytest.fixture
def login(tmp_path, monkeypatch):
    root, store = tmp_path / "rf", tmp_path / "store"
    root.mkdir()
    (root / "login_tests.robot").write_text(LOGIN, encoding="utf-8")
    export = tmp_path / "selenium.json"
    export.write_text(json.dumps(dict(name="SeleniumLibrary", version="6.0", keywords=[
        dict(name=name, doc="") for name in ("Close Browser", "Open Browser", "Input Text",
                                             "Wait Until Element Is Visible")])), encoding="utf-8")
    lib = from_json(export)
    save(store, lib)
    monkeypatch.delenv("RF_RAG_TARGET_PYTHON", raising=False)
    return root, Settings(catalog_dir=store), lib


def columns(diagram, mode):
    cols = diagram["layouts"][mode]
    ids = [ident for col in cols for ident in col["ids"]]
    assert len(ids) == len(set(ids)) == len(diagram["nodes"])
    assert set(ids) == {n["id"] for n in diagram["nodes"]}
    return {(col["label"], col.get("distance")): col["ids"] for col in cols}


def test_direct_calls_and_layers(login):
    root, config, _ = login
    with TestClient(create_web(root, config), base_url="http://127.0.0.1:8767") as api:
        summary = api.get("/api/workspace?compact=true").json()
        names = {n["id"]: n["name"] for n in summary["nodes"] + summary["suites"]}
        test = next(k for k, v in names.items() if v == "Valid Login")
        url = "/api/graph/" + test + "?structure=true&depth="
        diagram = api.get(url + "4").json()
        calls = columns(diagram, "calls")
        assert list(calls)[:3] == [("projectLabel", None), ("suite", None), ("testcase", None)]
        assert [names[i] for i in calls["callLevel", 1]] == [
            "Open Login Page Using Chrome Browser", "Login Page Opened",
            "Input Username And Password", "Home Page Opened", "Close Browser"]
        assert {names[i] for i in calls["callLevel", 2]} == {
            "Open Browser", "Wait Until Element Is Visible", "Input Username", "Input Pass"}
        assert [names[i] for i in calls["callLevel", 3]] == ["Write Field"]
        assert [names[i] for i in calls["callLevel", 4]] == ["Input Text"]
        layers = columns(diagram, "layers")
        assert [names[i] for i in layers["features", None]] == [
            "Login Page Opened", "Input Username And Password", "Home Page Opened"]
        assert {names[i] for i in layers["functional", None]} == {
            "Open Login Page Using Chrome Browser", "Input Username", "Input Pass"}
        assert [names[i] for i in layers["technical", None]] == ["Write Field"]
        assert {names[i] for i in layers["core", None]} == {
            "Open Browser", "Close Browser", "Wait Until Element Is Visible", "Input Text"}
        # Two paths to the same keyword, but a single card at the shortest distance.
        direct = calls["callLevel", 1][1]
        assert len([e for e in diagram["links"] if e["target"] == direct]) == 2
        site = next(e["sites"][0] for e in diagram["links"] if e["caller"] == test and e["target"] == direct)
        assert site["prefix"] == "GIVEN"
        shallow = api.get(url + "1").json()
        assert columns(shallow, "calls")["callLevel", 1] == calls["callLevel", 1]
        assert ("callLevel", 2) not in columns(shallow, "calls")
        assert [names[i] for i in columns(shallow, "layers")["core", None]] == ["Close Browser"]
        assert api.get("/assets/graph_layout.js").status_code == 200
        assert 'id="layout"' in api.get("/").text


def test_template_rows_remain_one_target(login):
    root, _, lib = login
    graph = analyze(root, [lib])
    test = next(k for k, v in graph.nodes.items() if v["name"] == "Invalid Login")
    view = neighborhood(graph, test, depth=3)
    view["layouts"] = graph_layouts(graph, view)
    link = next(e for e in view["links"] if e["sites"] and e["sites"][0]["role"] == "template")
    assert len(link["sites"]) == 3
    assert link["target"] in columns(view, "calls")["callLevel", 1]
    assert link["target"] in columns(view, "layers")["features", None]
    assert graph.nodes[link["target"]]["name"] == "Login with Invalid Credentials"


def test_repeated_and_recursive_calls(tmp_path):
    (tmp_path / "case.robot").write_text(
        "*** Test Cases ***\nCase\n    A\n    B\n    A\n*** Keywords ***\n"
        "A\n    A\n    B\nB\n    A\n    Missing\n", encoding="utf-8")
    graph = analyze(tmp_path, [])
    ids = {v["name"]: k for k, v in graph.nodes.items()}
    for focus, direction in [("Case", "both"), ("A", "out"), ("A", "in"), ("A", "both")]:
        view = neighborhood(graph, ids[focus], depth=4, direction=direction)
        view["layouts"] = graph_layouts(graph, view, direction)
        calls = columns(view, "calls")
        columns(view, "layers")
        if focus == "Case":
            assert calls["callLevel", 1] == [ids["A"], ids["B"]]
            assert len(next(e for e in view["links"] if e["target"] == ids["A"]
                            and e["caller"] == ids["Case"])["sites"]) == 2
        else:
            assert calls["focus", 0] == [ids["A"]]
            assert calls[("callers" if direction == "in" else "callLevel"), 1] == [ids["B"]]


def test_two_projects_do_not_merge_local_nodes(login):
    root, _, lib = login
    source = analyze(root, [lib])
    graph = Knowledge([("first", "One", source), ("second", "Two", source)])
    focus = next(k for k, v in graph.nodes.items() if v["name"] == "Close Browser")
    view = neighborhood(graph, focus, depth=2, projects=graph.projects)
    view["layouts"] = graph_layouts(graph, view)
    calls = columns(view, "calls")
    assert len(calls["projectLabel", None]) == len(calls["suite", None]) == 2
    assert len(calls["testcase", None]) == 4
    assert columns(view, "layers")["core", None] == [focus]
    project = calls["projectLabel", None][0]
    view = neighborhood(graph, project, depth=3, projects=graph.projects)
    view["layouts"] = graph_layouts(graph, view)
    calls = columns(view, "calls")
    assert len(calls["testcase", None]) == 2
    assert "Close Browser" in [graph.nodes[i]["name"] for i in calls["callLevel", 1]]
