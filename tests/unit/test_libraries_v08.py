import base64
import json
from pathlib import Path
import sys

from click.testing import CliRunner
from fastapi.testclient import TestClient
import pytest

from rf_rag.analysis.catalog import Catalog, Entry, from_spec, load, save
from rf_rag.analysis.libraries import update
from rf_rag.analysis.profiles import profile_list, reference
from rf_rag.analysis.workspace import workspace
from rf_rag.api.server import create_app
from rf_rag.cli.main import cli
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}
SUITE = """*** Settings ***
Resource    tools.resource
*** Test Cases ***
Use the browser
    Follow
"""
RESOURCE = """*** Settings ***
Library    SeleniumLibrary    AS    Web
*** Keywords ***
Follow
    Web.Open Browser    https://example.org    password=not-for-storage
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def file(name, text):
    return dict(name=name, data=base64.b64encode(text.encode()).decode())


def post(api, method, body, project="base"):
    return api.post(f"/api/import/{method}?project={project}", json=body, headers=HEADERS)


def selenium(version="6.1.0"):
    return Catalog(name="SeleniumLibrary", version=version, source="selenium.json",
                   keywords=[Entry(name="Open Browser", args=["url", "password=None"])])


def test_reference_and_version_guard(tmp_path):
    assert len(reference()) == 11 and sum(len(lib.keywords) for lib in reference()) == 329
    assert profile_list()["playwright"][0]["name"] == "Browser"
    config = Settings(catalog_dir=tmp_path / "store")
    write(tmp_path / "a.robot", "*** Test Cases ***\nOne\n    Log    hello\n")
    write(tmp_path / "requirements.txt", "robotframework==7.5.1\n")
    graph = workspace(tmp_path, config)
    assert graph.versions["builtin"] == "7.5.1"
    assert graph.summary()["edges"][0]["status"] == "resolved"
    write(tmp_path / "requirements.txt", "robotframework==6.1.1\n")
    graph = workspace(tmp_path, config)
    assert graph.dependencies[0]["status"] == "missing_version" and not graph.catalogs
    with pytest.raises(ValueError, match="documentation"):
        update(graph, config.catalog_dir, "profile", "standard")
    assert not config.catalog_dir.exists()
    write(tmp_path / "requirements.txt", "robotframework==7.5.1\n")
    graph = update(workspace(tmp_path, config), config.catalog_dir, "profile", "standard")
    graph = workspace(tmp_path, config)
    assert len(graph.catalogs) == 11
    assert len([n for n in graph.nodes.values() if n["kind"] == "library"]) == 329


def test_discovery_uses_resource_alias_and_local_python_without_execution(tmp_path):
    cfg = Settings(catalog_dir=tmp_path / "store")
    write(tmp_path / "sample.robot", SUITE)
    write(tmp_path / "tools.resource", RESOURCE.replace("*** Keywords ***", """Library    tools.py
Library    ${UNSET}
*** Keywords ***""").replace("    Web.Open Browser", "    Try This    1\n    Web.Open Browser"))
    write(tmp_path / "tools.py", '''raise RuntimeError("never imported")
@keyword("Try This")
def action(value: int, optional=0):
    """Test."""
''')
    write(tmp_path / "requirements.txt", "robotframework-seleniumlibrary==6.1.0")
    write(tmp_path / "docs" / "selenium.libspec", """<keywordspec name="SeleniumLibrary" type="LIBRARY">
    <version>6.1.0</version><keywords><kw name="Open Browser"><arguments>
    <arg repr="url: str"/><arg repr="browser=firefox"/></arguments><doc>Open.</doc></kw></keywords>
    </keywordspec>""")
    graph = workspace(tmp_path, cfg)
    assert graph.versions == {"seleniumlibrary": "6.1.0"}
    assert {d["status"] for d in graph.dependencies} >= {"local", "dynamic", "ready"}
    assert all(e["status"] == "resolved" for e in graph.summary()["edges"])
    assert graph.metadata.keywords[-1].arguments == ["value: int", "optional=0"]
    assert graph.catalogs[0].keywords[0].args == ("url: str", "browser=firefox")
    assert not cfg.catalog_dir.exists()


def test_xml_entities_and_conflicts_are_rejected(tmp_path):
    path = write(tmp_path / "bad.libspec", '<!DOCTYPE foo [<!ENTITY x "x">]><keywordspec name="X"/>')
    with pytest.raises(ValueError, match="entities"):
        from_spec(path)
    write(tmp_path / "sample.robot", SUITE)
    write(tmp_path / "tools.resource", RESOURCE)
    cfg = Settings(catalog_dir=tmp_path / "store")
    save(cfg.catalog_dir, selenium())
    save(cfg.catalog_dir, selenium("7.0.0"))
    graph = update(workspace(tmp_path, cfg), cfg.catalog_dir, "sync", "")
    assert graph.dependencies[0]["status"] == "ambiguous"
    assert not graph.catalogs
    graph = update(graph, cfg.catalog_dir, "add", "SeleniumLibrary", "6.1.0")
    assert len(graph.catalogs) == 1
    assert graph.impact("SeleniumLibrary", "6.1.0", "7.0.0")["old"] == "6.1.0"


def test_project_purge_respects_other_projects_and_search(tmp_path, monkeypatch):
    cfg = Settings(catalog_dir=tmp_path / "store")
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(cfg.catalog_dir))
    save(cfg.catalog_dir, selenium())
    first, second = tmp_path / "first", tmp_path / "second"
    for root in (first, second):
        write(root / "test.robot", SUITE)
        write(root / "tools.resource", RESOURCE)
        update(workspace(root, cfg), cfg.catalog_dir, "sync", "")
    def change(root, action):
        return update(workspace(root, cfg), cfg.catalog_dir, action, "SeleniumLibrary", "6.1.0")
    with TestClient(create_app()) as api:
        params = dict(root=str(first), q="Open Browser", mode="text", include_catalog=True)
        assert api.get("/search", params=params).json()["results"]
        change(first, "hide")
        assert not api.get("/search", params=params).json()["results"]
        assert api.get("/analysis/libraries", params={"root": str(first)}).json()["dependencies"][0]["status"] == "hidden"
        assert api.get("/search", params={**params, "root": str(second)}).json()["results"]
        change(first, "show")
        with pytest.raises(ValueError, match="Another registered"):
            change(first, "purge")
        change(second, "remove")
        change(first, "purge")
        assert not load(cfg.catalog_dir)
        assert not api.get("/search", params=params).json()["results"]
        assert (first / "tools.resource").read_text() == RESOURCE
        assert workspace(first, cfg).dependencies[0]["status"] == "excluded"


def test_web_persistence_and_profile_no_execution(tmp_path):
    cfg = Settings(catalog_dir=tmp_path / "store")
    save(cfg.catalog_dir, selenium())
    body = dict(kind="project", source="local", files=[file("folder/test.robot", SUITE),
          file("folder/tools.resource", RESOURCE), file("folder/requirements.txt",
          "robotframework-seleniumlibrary==6.1.0\nrobotframework==7.5.1\n")])
    with TestClient(create_web(tmp_path, cfg), base_url=BASE) as api:
        preview = post(api,"preview",body).json()
        assert preview["stats"]["resolved"] == 2
        assert preview["dependencies"][0]["version"] == "6.1.0"
        project = post(api,"confirm",dict(token=preview["token"], persist=True)).json()["project"]
        old = api.get("/api/definitions", params={"project":project,"kind":"testcase"}).json()
        assert post(api,"libraries",dict(action="profile",name="standard"),project).status_code == 200
        assert api.get("/api/stats", params={"project":project}).json()["catalog_keywords"] == 330
        assert post(api,"libraries",dict(action="purge",name="SeleniumLibrary"),project).status_code == 409
    assert "not-for-storage" not in next(cfg.catalog_dir.rglob("*.project.json")).read_text()
    with TestClient(create_web(tmp_path,cfg), base_url=BASE) as api:
        now = api.get("/api/definitions", params={"project":project,"kind":"testcase"}).json()
        assert now["items"][0]["id"] in [item["id"] for item in old["items"]]
        assert api.get("/api/stats", params={"project":project}).json()["catalog_keywords"] == 330
        assert post(api,"libraries",dict(action="forget",confirm=True),project).status_code == 200
        assert not list(cfg.catalog_dir.rglob("*.project.json"))
        assert len(load(cfg.catalog_dir)) == 1


def test_capture_guard_and_cli_bundle(tmp_path, monkeypatch):
    runner = CliRunner()
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(tmp_path / "store"))
    filename = tmp_path / "portable.json"
    args = ["catalog", "capture", "--python", sys.executable, "--library", "BuiltIn", "--output", str(filename)]
    assert runner.invoke(cli,args).exit_code == 2 and not filename.exists()
    assert runner.invoke(cli,["catalog", "manage", "purge", "SeleniumLibrary"]).exit_code == 2
    from rf_rag.analysis import capture
    def run(cmd, cwd, timeout=60):
        if "-c" in cmd:
            return b'["6.1.1", {}]'
        Path(cmd[-1]).write_text(json.dumps(dict(name="BuiltIn", version="6.1.1",
                                                 keywords=[dict(name="Example", args=[])])))
        return b""
    monkeypatch.setattr(capture, "_run", run)
    result = runner.invoke(cli,[*args, "--trusted"])
    assert result.exit_code == 0, result.output
    assert not (tmp_path / "store").exists()
    assert runner.invoke(cli, ["catalog","import",str(filename)]).exit_code == 0
    assert load(tmp_path / "store")[0].version == "6.1.1"


def test_translation_overlay_does_not_replace_catalog(tmp_path):
    cfg = Settings(catalog_dir=tmp_path / "store")
    save(cfg.catalog_dir, selenium())
    write(tmp_path / "suite.robot", SUITE)
    write(tmp_path / "tools.resource", RESOURCE)
    with TestClient(create_web(tmp_path, cfg), base_url=BASE) as api:
        command = dict(action="translate", name="SeleniumLibrary", version="6.1.0", translation=dict(
            language="fr", version="1", file=file("fr.json", '{"Open Browser":"Ouvrir le navigateur"}')))
        assert post(api, "libraries", command).status_code == 200
        assert post(api, "libraries", command).status_code == 409
        assert api.get("/api/definitions?q=Ouvrir").json()["total"] == 1
    assert not load(cfg.catalog_dir)[0].keywords[0].translations
    graph = workspace(tmp_path, cfg)
    assert graph.catalogs[0].keywords[0].label("fr") == "Ouvrir le navigateur"


def test_purge_historical_version_keeps_active_version(tmp_path):
    cfg = Settings(catalog_dir=tmp_path / "store")
    for v in ("6.1.0", "7.0.0"):
        save(cfg.catalog_dir, selenium(v))
    write(tmp_path / "suite.robot", SUITE)
    write(tmp_path / "tools.resource", RESOURCE)
    graph = update(workspace(tmp_path, cfg), cfg.catalog_dir, "add", "SeleniumLibrary", "6.1.0")
    update(graph, cfg.catalog_dir, "purge", "SeleniumLibrary", "7.0.0")
    assert workspace(tmp_path, cfg).versions == {"seleniumlibrary": "6.1.0"}
    assert len(load(cfg.catalog_dir)) == 1


def test_index_reports_required_library_and_does_not_import_code(tmp_path, monkeypatch):
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(tmp_path / "store"))
    write(tmp_path / "suite.robot", "*** Settings ***\nLibrary    Helpers\n*** Test Cases ***\nOne\n    Run Job\n")
    write(tmp_path / "Helpers.py", "raise RuntimeError('not executed')\ndef run_job(value=5): pass\n")
    with TestClient(create_app()) as api:
        response = api.post("/index/local", json={"root": str(tmp_path)})
        assert response.status_code == 200
        assert response.json()["dependencies"][0]["status"] == "local"
        graph = api.get("/analysis/graph", params={"root": str(tmp_path)}).json()
        assert graph["edges"][0]["status"] == "resolved"
    assert not (tmp_path / "store").exists()


def test_web_bundle_multiple_libraries_reloaded_without_python_execution(tmp_path):
    cfg = Settings(catalog_dir=tmp_path / "store")
    libs = [selenium(), Catalog(name="Browser", version="21.1.1", keywords=[Entry(name="Click")])]
    payload = json.dumps(dict(format="rf-rag/catalog-v1", libraries=[c.model_dump() for c in libs]))
    with TestClient(create_web(tmp_path, cfg), base_url=BASE) as api:
        body = dict(kind="catalog", source="local", files=[file("portable.json", payload)])
        preview = post(api,"preview",body).json()
        assert len(preview["catalogs"]) == 2
        assert post(api,"confirm",dict(token=preview["token"], persist=True)).status_code == 200
        assert post(api,"libraries",dict(action="profile",name="playwright")).status_code == 200
    assert len(load(cfg.catalog_dir)) == 2
    assert workspace(tmp_path,cfg).versions["browser"] == "21.1.1"
