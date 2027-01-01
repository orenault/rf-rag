"""Different catalog versions coexist; a project only resolves calls against its own pin."""
import json

import pytest
from fastapi.testclient import TestClient

from rf_rag.analysis import acquisition
from rf_rag.analysis.catalog import load
from rf_rag.analysis.profiles import RF_REFERENCE
from rf_rag.analysis.workspace import workspace
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}
LATEST, OLDER = "21.1.1", "19.0.0"


def post(api, endpoint, **data):
    response = api.post("/api/import/" + endpoint, json=data, headers=HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "rf"
    root.mkdir()
    (root / "login.robot").write_text(
        "*** Settings ***\nLibrary    Browser\n*** Test Cases ***\nLogin\n    Click    #submit\n",
        encoding="utf-8",
    )
    config = Settings(catalog_dir=tmp_path / "catalog", target_python=None)
    calls = []

    def download(url, **kwargs):
        version = url.removeprefix(acquisition.BROWSER_FILES + "Browser-").removesuffix(".json")
        assert version in (LATEST, OLDER)
        calls.append(version)
        keywords = [dict(name="Click", args=["selector"], doc="Browser " + version)]
        if version == OLDER:
            keywords.append(dict(name="Legacy Click", doc="Only in the older release"))
        return json.dumps(dict(name="Browser", version=version, keywords=keywords)).encode()

    monkeypatch.setattr(acquisition, "download", download)
    return root, config, calls


def web(root, config):
    return TestClient(create_web(root, config, stop=lambda: None), base_url=BASE)


@pytest.mark.parametrize("first,second", [(LATEST, OLDER), (OLDER, LATEST)])
def test_two_versions_persist_and_switch_explicitly(project, first, second):
    root, config, downloads = project
    with web(root, config) as api:
        for version in (first, second, first, second):
            result = post(api, "acquire", name="Browser", version=version)
            assert result["libraries"][0]["active"] is (version == first)
        assert downloads == [first, second]
        assert {lib.version for lib in load(config.catalog_dir)} == {OLDER, LATEST}
        check_versions(api, first)
        post(api, "libraries", name="Browser", version=second, action="add")
        check_versions(api, second)
        assert downloads == [first, second]
    with web(root, config) as api:
        check_versions(api, second)
        post(api, "libraries", name="Browser", version=first, action="purge", confirm=True)
        assert [c["version"] for c in api.get("/api/workspace?compact=true").json()["catalogs"]] == [second]
        assert api.get("/api/libraries").json()["active"][0]["version"] == second


def check_versions(api, selected):
    data = api.get("/api/workspace?compact=true").json()
    assert data["versions"] == {"browser": selected}
    assert {c["version"]: c["active"] for c in data["catalogs"]} == {
        OLDER: selected == OLDER, LATEST: selected == LATEST}
    stats = api.get("/api/stats").json()
    assert stats["snapshots"] == 2 and stats["catalog_keywords"] == 3
    assert stats["inactive_keywords"] == (2 if selected == LATEST else 1)
    results = api.get("/api/definitions?library=Browser&q=Click").json()["items"]
    clicks = [row for row in results if row["name"] == "Click"]
    assert [row["usages"] for row in clicks] == [1, 0]
    assert clicks[0]["version"] == selected and clicks[0]["id"] != clicks[1]["id"]
    for row in clicks:
        ctx = api.get("/api/context/" + row["id"]).json()
        assert ctx["definition"]["documentation"] == "Browser " + row["version"]
        assert len(ctx["tests"]) == row["usages"]
    assert api.get("/api/definitions?library=Browser&version=" + OLDER).json()["total"] == 2
    for old, new in [(OLDER, LATEST), (LATEST, OLDER)]:
        result = api.get("/api/impact", params=dict(library="Browser", old=old, new=new))
        assert result.status_code == 200 and result.json()["changes"]
    overall = api.get("/api/stats?project=all").json()
    assert overall["catalog_keywords"] == 3 and overall["inactive_keywords"] == stats["inactive_keywords"]


def test_history_does_not_leak_into_call_resolution_or_llm(project):
    from rf_rag.analysis.explorer import Explorer
    from rf_rag.analysis.knowledge import Knowledge

    root, config, _ = project
    with web(root, config) as api:
        for v in (LATEST, OLDER):
            post(api, "acquire", name="Browser", version=v)
        first = workspace(root, config)
        assert [lib.version for lib in first.catalogs] == [LATEST]
        assert len(first.reverse) == 1
        e = Explorer(first)
        assert e.evidence("Legacy Click")["total"] == 0
        assert e.evidence("Legacy Click", version=OLDER)["total"] == 1
        assert e.evidence("Click")["items"][0]["version"] == LATEST
        archived = e.search("Legacy Click")["items"][0]
        assert e.diagram(archived["id"])["links"] == []
        second = workspace(root, config, versions={"browser": OLDER})
        all_projects = Knowledge([("one", "One", first), ("two", "Two", second)])
        assert {c.version: all_projects.catalog_info(c)["projects"] for c in all_projects.catalogs} == {
            LATEST: ["one"], OLDER: ["two"]}
        post(api, "libraries", name="Browser", action="hide")
        assert api.get("/api/definitions?library=Browser").json()["total"] == 0
        post(api, "libraries", name="Browser", action="show")
        check_versions(api, LATEST)


def test_bundled_standard_and_another_release(project, monkeypatch):
    root, config, _ = project
    from rf_rag.analysis.catalog import from_json
    file = root.parent / "BuiltIn-6.1.1.json"
    file.write_text(json.dumps(dict(name="BuiltIn", version="6.1.1", keywords=[dict(name="Log", doc="Log")])),
                    encoding="utf-8")
    older = from_json(file)
    with web(root, config) as api:
        post(api, "acquire", name="standard", version=RF_REFERENCE, libraries=["BuiltIn"])
        monkeypatch.setattr(acquisition, "collect", lambda *a, **k: [older])
        post(api, "acquire", name="standard", version="6.1.1", libraries=["BuiltIn"])
        post(api, "libraries", name="BuiltIn", action="add", version="6.1.1")
    graph = workspace(root, config)
    assert graph.versions == {"builtin": "6.1.1"}
    assert {lib.version for lib in graph.catalog_versions} == {"6.1.1", RF_REFERENCE}
    assert len(graph.catalogs) == 1
