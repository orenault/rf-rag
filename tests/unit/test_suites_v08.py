"""Containment and usage across isolated web projects, without installing libraries."""
from base64 import b64encode
import json

from fastapi.testclient import TestClient

from rf_rag.analysis.explorer import Explorer
from rf_rag.analysis.graph import analyze
from rf_rag.analysis.usages import UsageIndex
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}
SUITE = "*** Test Cases ***\nLogin\n    Check\nLogout\n    Check\n*** Keywords ***\nCheck\n    Log    hello\n"


def client(tmp_path):
    return TestClient(create_web(tmp_path, Settings(catalog_dir=tmp_path / "store")), base_url=BASE)


def imported(api, files, persist=False):
    data = [dict(name=name, data=b64encode(text.encode()).decode()) for name, text in files.items()]
    preview = api.post("/api/import/preview", headers=HEADERS,
                       json=dict(kind="project", source="local", files=data))
    assert preview.status_code == 200, preview.text
    result = api.post("/api/import/confirm", headers=HEADERS,
                      json=dict(token=preview.json()["token"], persist=persist))
    assert result.status_code == 200, result.text
    return result.json()["project"]


def test_suite_navigation_and_containment(tmp_path):
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "login.robot").write_text(SUITE, encoding="utf-8")
    (tmp_path / "empty.robot").write_text("*** Settings ***\n", encoding="utf-8")
    with client(tmp_path) as api:
        rows = api.get("/api/definitions?kind=suite&q=login").json()["items"]
        assert [r["source"] for r in rows] == ["a/login.robot", "b/login.robot"]
        assert rows[0]["id"] != rows[1]["id"]
        assert rows[0]["test_count"] == 2
        suite = rows[0]["id"]
        detail = api.get("/api/context/" + suite).json()
        assert [t["name"] for t in detail["members"]] == ["Login", "Logout"]
        test = detail["members"][0]["id"]
        assert api.get("/api/context/" + test).json()["suite"]["id"] == suite
        assert api.get("/api/definitions").json()["total"] == 6
        graph = api.get("/api/graph/" + suite + "?depth=1").json()
        assert len(graph["nodes"]) == 3 and len(graph["links"]) == 2
        assert all(e["kind"] == "contains" and not e["sites"] for e in graph["links"])
        assert "e0@-.->" in graph["mermaid"]
        assert api.get("/api/graph/" + test + "?direction=in").json()["links"][0]["caller"] == suite
        assert api.get("/api/graph/" + test + "?direction=out").json()["links"][0]["sites"]
        stats = api.get("/api/stats").json()
        assert (stats["suites"], stats["tests"], stats["sites"], stats["resolved"]) == (3, 4, 6, 4)
        assert api.get("/api/definitions?kind=suite&q=empty").json()["items"][0]["test_count"] == 0
        assert api.get("/api/workspace?compact=true").json()["suites"][0]["name"] == "empty"


def test_large_suite_is_bounded_in_diagram_only(tmp_path):
    tests = "".join(f"Case {i}\n    Log    ok\n" for i in range(75))
    (tmp_path / "many.robot").write_text("*** Test Cases ***\n" + tests, encoding="utf-8")
    explorer = Explorer(analyze(tmp_path, []))
    suite = explorer.search(kind="suite")["items"][0]["id"]
    assert len(explorer.context(suite)["members"]) == 75
    diagram = explorer.diagram(suite)
    assert diagram["truncated"] and len(diagram["nodes"]) == 60


def files(version="1.0", doc="Send data"):
    return {"suite.robot": "*** Settings ***\nResource    shared.resource\n*** Test Cases ***\n"
                           "Check\n    Wrap\n    Wrap\n",
            "shared.resource": "*** Settings ***\nLibrary    Team    AS    MyLib\n*** Keywords ***\n"
                               "Wrap\n    MyLib.Push Data\n    MyLib.Push Data\n",
            "Team.json": json.dumps(dict(name="Team", version=version,
                                         keywords=[dict(name="Push Data", doc=doc, args=[])]))}


def test_cross_project_isolation_versions_and_navigation(tmp_path):
    with client(tmp_path) as api:
        first = imported(api, files())
        second = imported(api, files())
        imported(api, files("2.0"))
        imported(api, files(doc="Different export"))
        missing = files()
        del missing["Team.json"]
        last = imported(api, missing)
        rows = api.get("/api/usages?q=team").json()["items"]
        assert [(r["projects"], r["calls"]) for r in rows] == [(2, 4), (1, 2), (1, 2)]
        assert len({r["id"] for r in rows}) == 3
        assert api.get("/api/usages?offset=1&limit=1").json()["items"] == [rows[1]]
        detail = api.get("/api/usages/" + rows[0]["id"]).json()["items"]
        assert [r["project"] for r in detail] == [first, second]
        for item in detail:
            assert item["usages"][0]["lines"] == [5, 6]
            assert len(item["tests"]) == 1
            assert [n["name"] for n in item["tests"][0]["path"]] == ["Check", "Wrap", "Push Data"]
            target = item["definition"]["id"]
            assert api.get(f"/api/usages?target={target}&project={item['project']}").json()["items"][0] == rows[0]
        assert api.get(f"/api/usages?target={target}&project={last}").status_code == 404
        assert api.get("/api/usages/missing").status_code == 404
        assert api.get("/api/stats?project=" + last).json()["unresolved"] == 2
        overview = api.get("/api/workspace?project=all").json()
        assert len(overview["nodes"]) == 13
        assert api.get("/api/stats?project=all").json()["total_keywords"] == 8
        assert api.get("/api/stats?project=all").json()["unresolved"] == 2


def test_shared_python_files_survive_restart_without_running_code(tmp_path):
    def local(folder, body):
        return {"suite.robot": f"*** Settings ***\nLibrary    {folder}/Team.py\n"
                               "*** Test Cases ***\nLogin\n    Team.Push Data\n",
                f"{folder}/Team.py": "raise SystemExit()\ndef push_data():\n    " + body + "\n"}

    with client(tmp_path) as api:
        first = imported(api, local("folder", "pass"), persist=True)
        second = imported(api, local("other", "pass"), persist=True)
        imported(api, local("different", "return 1"), persist=True)
    with client(tmp_path) as api:
        rows = api.get("/api/usages").json()["items"]
        assert [(r["projects"], r["version"]) for r in rows] == [(2, None), (1, None)]
        detail = api.get("/api/usages/" + rows[0]["id"]).json()["items"]
        assert {row["project"] for row in detail} == {first, second}
        assert all(row["tests"][0]["test"]["name"] == "Login" for row in detail)
        assert all(api.get(f"/api/definitions?project={key}&kind=suite").json()["total"] == 1
                   for key in (first, second))


def test_unresolved_and_ambiguous_never_count_as_usages(tmp_path):
    (tmp_path / "suite.robot").write_text("*** Settings ***\nLibrary    First.py\nLibrary    Second.py\n"
                                          "*** Test Cases ***\nCase\n    Push\n    ${kw}\n", encoding="utf-8")
    for lib in ("First", "Second"):
        (tmp_path / (lib + ".py")).write_text("def push():\n    pass\n", encoding="utf-8")
    graph = analyze(tmp_path, [])
    index = UsageIndex({"local": graph})
    assert index.search()["total"] == 0
    assert {row["calls"] for row in index.search("push")["items"]} == {0}
    assert [e["status"] for edges in graph.edges.values() for e in edges] == ["ambiguous", "dynamic"]
