"""The knowledge view is a union of evidence, never a shared import namespace."""
import json
from base64 import b64encode

from fastapi.testclient import TestClient
import pytest

from rf_rag import import_guide, import_library, open_knowledge, open_workspace
from rf_rag.analysis.catalog import from_json, save
from rf_rag.analysis.profiles import RF_REFERENCE
from rf_rag.api.server import create_app
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}


@pytest.fixture
def project(tmp_path, monkeypatch):
    root, catalog = tmp_path / "rf", tmp_path / "store"
    root.mkdir()
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(catalog))
    monkeypatch.delenv("RF_RAG_TARGET_PYTHON", raising=False)
    return root, Settings(catalog_dir=catalog)


def upload(api, files):
    data = [dict(name=name, data=b64encode(text.encode()).decode()) for name, text in files.items()]
    preview = api.post("/api/import/preview", headers=HEADERS,
                       json=dict(kind="project", source="local", files=data))
    assert preview.status_code == 200, preview.text
    result = api.post("/api/import/confirm", headers=HEADERS,
                      json=dict(token=preview.json()["token"], persist=True))
    assert result.status_code == 200, result.text
    return result.json()["project"]


def test_login_template_and_bdd_provenance(project):
    root, config = project
    (root / "step.robot").write_text(
        "*** Keywords ***\nLogin Page Opened\n    Log    one\nInput Username And Password\n    Log    two\n"
        "Home Page Opened\n    Log    three\nError Message Displayed\n    Log    four\n", encoding="utf-8")
    (root / "login_tests.robot").write_text(
        "*** Settings ***\nResource    step.robot\nTest Setup    Login Page Opened\nTest Teardown    Close Browser\n"
        "*** Test Cases ***\nValid Login\n    GIVEN Login Page Opened\n    WHEN Input Username And Password    a    b\n"
        "    THEN Home Page Opened\nInvalid Login\n    [Template]    Login with Invalid Credentials\n"
        "    ${valid_username}    ${invalid_data}\n    ${invalid_data}    ${valid_password}\n"
        "    ${invalid_data}    ${invalid_data}\n*** Keywords ***\nLogin with Invalid Credentials\n"
        "    [Arguments]    ${username}    ${password}\n    Given Login Page Opened\n"
        "    When Input Username And Password    ${username}    ${password}\n    Then Error Message Displayed\n",
        encoding="utf-8")
    with TestClient(create_web(root, config), base_url=BASE) as api:
        rows = api.get("/api/definitions?kind=testcase").json()["items"]
        ids = {n["name"]: n["id"] for n in rows}
        summary = api.get("/api/workspace?compact=true").json()
        assert summary["scenarios"] == []
        valid, invalid = summary["bdd_tests"]
        assert valid["id"] == ids["Valid Login"] and valid["template"] is None
        assert [step["name"] for step in valid["steps"]] == [
            "GIVEN Login Page Opened", "WHEN Input Username And Password", "THEN Home Page Opened"]
        assert invalid["id"] == ids["Invalid Login"]
        assert invalid["template"]["name"] == "Login with Invalid Credentials"
        assert invalid["template"]["lines"] == [12, 13, 14]
        assert [step["line"] for step in invalid["steps"]] == [18, 19, 20]
        assert all(step["caller"] == invalid["template"]["id"] for step in invalid["steps"])
        assert all(step["status"] == "resolved" for test in (valid, invalid) for step in test["steps"])
        assert "invalid_data" not in json.dumps(summary["bdd_tests"])
        stats = api.get("/api/stats").json()
        assert (stats["tests"], stats["bdd_tests"], stats["scenarios"]) == (2, 2, 0)
        calls = api.get("/api/context/" + ids["Valid Login"]).json()["calls"]
        assert [c["status"] for c in calls] == ["resolved"] * 4 + ["unresolved"]
        assert calls[1]["name"] == "GIVEN Login Page Opened"
        assert calls[1]["definition"]["source"] == "step.robot"
        calls = api.get("/api/context/" + ids["Invalid Login"]).json()["calls"]
        assert [c["role"] for c in calls] == ["setup", "template", "template", "template", "teardown"]
        assert all(c["arity"] == 2 for c in calls[1:4])
        view = api.get("/api/graph/" + ids["Invalid Login"] + "?structure=true&depth=4").json()
        assert {n["kind"] for n in view["nodes"]} == {"project", "suite", "testcase", "robot"}
        sites = next(e["sites"] for e in view["links"] if e["target"] == calls[1]["target"])
        assert [s["line"] for s in sites] == [12, 13, 14]
        assert [p["name"] for p in view["pending"] if p["caller"] == ids["Invalid Login"]] == ["Close Browser"]
        assert ':::test' in view["mermaid"] and "style n0 stroke-width:5px" in view["mermaid"]
        assert all("classDef " + style in view["mermaid"] for style in ["project", "suite", "test", "catalog", "local"])
        project_id = next(n["id"] for n in view["nodes"] if n["kind"] == "project")
        diagram = api.get("/api/graph/" + project_id + "?structure=true&depth=3").json()
        assert any(n["id"] == ids["Valid Login"] for n in diagram["nodes"])


def test_bdd_priority_defaults_and_overrides(project):
    root, config = project
    (root / "data.robot").write_text(
        "*** Settings ***\nTest Template    Check\nTest Setup    Check\nTest Teardown    Check\n"
        "*** Test Cases ***\nRows\n    ${var}    a\n    ...    b\n    [Setup]    None\n"
        "Override\n    1\n    [Template]    Given Check\n    [Teardown]    NONE\n"
        "Literal\n    [Template]    NONE\n    GIVEN Check\n    And Check\n    But Missing\n"
        "Fallback\n    [Template]    NONE\n    Given Only Literal\n"
        "Dynamic\n    [Template]    ${provider}\n    1\n"
        "*** Keywords ***\nCheck\n    Log    one\nGiven Check\n    Log    two\n"
        "Given Only Literal\n    Log    three\n", encoding="utf-8")
    e = open_workspace(root, config=config)
    cases = {i["name"]: e.context(i["id"])["calls"] for i in e.search(kind="testcase")["items"]}
    assert [c["role"] for c in cases["Rows"]] == ["template", "teardown"]
    assert cases["Rows"][0]["arity"] == 3
    assert cases["Override"][1]["definition"]["name"] == "Check"
    assert cases["Literal"][1]["definition"]["name"] == "Check"
    assert cases["Fallback"][1]["definition"]["name"] == "Given Only Literal"
    assert cases["Literal"][2]["definition"]["name"] == "Check"
    assert cases["Literal"][3]["status"] == "unresolved"
    assert cases["Dynamic"][1]["status"] == "dynamic"
    test, = e.overview()["bdd_tests"]
    assert test["name"] == "Literal"
    assert [step["name"] for step in test["steps"]] == ["GIVEN Check", "And Check", "But Missing"]
    assert [step["status"] for step in test["steps"]] == ["resolved", "resolved", "unresolved"]
    assert [step["phase"] for step in test["steps"]] == ["given", "and", "but"]


def test_bdd_and_features_keep_distinct_sources_after_restart(project):
    root, config = project
    files = {
        "sample.robot": ("Language: de\nLanguage: French\n*** Testfälle ***\nAnmeldung\n    Angenommen Offen\n"
                         "    Wenn ${aktion}\n    Dann Unbekannt\n    Mais que Offen\nNormal\n    Offen\n"
                         "*** Schlüsselwörter ***\nOffen\n    Log    OK\n"),
        "sample.feature": "Feature: Login\nScenario: Anmeldung\n  Given a session\n",
    }
    with TestClient(create_web(root, config), base_url=BASE) as api:
        key = upload(api, files)
    with TestClient(create_web(root, config), base_url=BASE) as api:
        for scope in (key, "all"):
            query = {"project": scope}
            result = api.get("/api/workspace", params=query).json()
            test, = result["bdd_tests"]
            scenario, = result["scenarios"]
            assert (test["source"], scenario["source"]) == ("sample.robot", "sample.feature")
            assert [step["status"] for step in test["steps"]] == ["resolved", "dynamic", "unresolved", "resolved"]
            assert [step["language"] for step in test["steps"]] == ["de", "de", "de", "fr"]
            assert test["suite"] == result["suites"][0]["id"]
            stats = api.get("/api/stats", params=query).json()
            assert (stats["tests"], stats["bdd_tests"], stats["scenarios"]) == (2, 1, 1)
            assert api.get("/api/context/" + test["steps"][0]["target"], params=query).status_code == 200
    with TestClient(create_app()) as api:
        params = dict(root=str(root), kind="testcase", q="Anmeldung")
        row, = api.get("/knowledge/search", params=params).json()["items"]
        assert row["bdd"] == test


def test_project_union_and_localized_snapshot(project):
    root, config = project
    content = ("Language: fr\n*** Cas de test ***\nConnexion\n    Étant donné que Session ouverte\n"
               "    Quand Session ouverte\n    Alors Absent\n*** Mots-clés ***\nSession ouverte\n    Log    OK\n")
    (root / "login.robot").write_text(content, encoding="utf-8")
    with TestClient(create_web(root, config), base_url=BASE) as api:
        second = upload(api, {"login.robot": content, "more.robot": "*** Keywords ***\nAbsent\n    Log    no\n"})
        assert api.post("/api/import/libraries?project=all", headers=HEADERS,
                        json={"action": "hide", "name": "BuiltIn"}).status_code == 404
        assert api.get("/api/doctor?project=all").status_code == 200
        assert api.get("/api/definitions?kind=suite&project=all").json()["total"] == 3
        assert 'data-tab="cross"' not in api.get("/").text
    e = open_knowledge(root, config=config)
    assert e.statistics()["total_keywords"] == 3
    assert e.statistics()["projects"] == 2
    assert e.statistics()["bdd_tests"] == 2
    for row in e.evidence("connexion", kind="testcase")["items"]:
        assert [s["status"] for s in row["steps"]] == ["resolved", "resolved", "unresolved"]
        assert row["project"] in {"base", second}
        assert row["bdd"]["project"] == row["project"]
        assert row["bdd"]["steps"][-1]["target"] is None
    assert e.search("Session ouverte")["total"] == 2


def test_knowledge_audit_inactive_catalog_and_http(project):
    root, config = project
    import_library("standard", RF_REFERENCE, libraries=["BuiltIn"], config=config, root=root)
    file = root / "example.json"
    file.write_text(json.dumps(dict(name="Example", version="1", keywords=[
        dict(name="Probe", doc="Check the result", args=["value"])])), encoding="utf-8")
    save(config.catalog_dir, from_json(file))
    with TestClient(create_app()) as api:
        stats = api.get("/knowledge/stats", params={"root": str(root)}).json()
        assert stats["total_keywords"] == 110 and stats["inactive_keywords"] == 1
        rows = api.get("/knowledge/search", params={"root": str(root), "q": "result", "version": "1"}).json()
        assert rows["total"] == 1
        item = rows["items"][0]
        assert item["name"] == "Probe" and item["projects"] == [] and item["arguments"]
        assert api.get("/knowledge/context/" + item["id"], params={"root": str(root)}).json()["calls"] == []
        assert api.get("/knowledge/search?limit=31").status_code == 422


def test_markdown_is_passive_and_versioned(project):
    root, config = project
    file = root / "Guide.md"
    file.write_text("# Login\nUse the template\n```robot\n# example\n```\n## Examples\n<script>test()</script>",
                    encoding="utf-8")
    report = import_guide(file, source="https://example.org/ref", rf_version="6.1.1", config=config)
    assert report["sections"] == 2
    with TestClient(create_web(root, config), base_url=BASE) as api:
        assert api.get("/api/stats?project=all").json()["total_keywords"] == 0
        data = dict(name="SKILL.md", text="# Check\nNever run this.")
        assert api.post("/api/guides", json=data).status_code == 403
        assert api.post("/api/guides", json=dict(data, name="../a.md"), headers=HEADERS).status_code == 422
        assert api.post("/api/guides", json=data, headers=HEADERS).status_code == 200
        assert api.get("/api/stats?project=all").json()["guides"] == 2
        item = api.get("/api/definitions?kind=guide&project=all&q=template").json()["items"][0]
        assert api.get("/api/graph/" + item["id"] + "?project=all").status_code == 404
        assert api.get("/api/context/" + item["id"] + "?project=all").json()["definition"]["line"] == 1
    e = open_knowledge(root, config=config)
    assert e.search(kind="guide", version="7.5.1")["total"] == 0
    chosen = e.evidence("test()", kind="guide", version="6.1.1")["items"][0]
    assert chosen["documentation"].endswith("<script>test()</script>")
    assert chosen["source"] == "https://example.org/ref" and chosen["trust"] == "reference_only"
    assert e.statistics()["sections"] == 3
