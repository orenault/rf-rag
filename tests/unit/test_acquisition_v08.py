"""Version selection and dependency evidence. All network and collection requests are local."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from click.testing import CliRunner
from fastapi.testclient import TestClient
import pytest

from rf_rag.analysis import acquisition, capture
from rf_rag.analysis.catalog import load
from rf_rag.analysis.environment import inspect_target
from rf_rag.analysis.libraries import read_policy
from rf_rag.analysis.workspace import workspace
from rf_rag.api.server import create_app
from rf_rag.cli.main import cli
from rf_rag.config.settings import Settings
from rf_rag.index import url_source
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}


def spec(name="Browser", version="21.1.1", keywords=None):
    if keywords is None:
        keywords = [{"name": "New Page", "doc": "Open a page", "args": ["url"]}]
    return json.dumps(dict(name=name, version=version, keywords=keywords)).encode()


def setup_project(tmp_path, monkeypatch):
    root, store = tmp_path / "project", tmp_path / "cache"
    root.mkdir()
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(store))
    monkeypatch.delenv("RF_RAG_TARGET_PYTHON", raising=False)
    monkeypatch.setattr(acquisition, "download", lambda *a, **k: pytest.fail("unexpected network"))
    return root, Settings(catalog_dir=store)


def web(root, config, **options):
    return TestClient(create_web(root, config, **options), base_url=BASE)


def request(api, action="acquire", **payload):
    return api.post("/api/import/" + action, json=payload, headers=HEADERS)


def test_published_versions_and_persistence(tmp_path, monkeypatch):
    root, cfg = setup_project(tmp_path, monkeypatch)
    (root / "requirements.txt").write_text("robotframework-browser==20.2.0")
    (root / "sample.robot").write_text("*** Settings ***\nLibrary    Browser\n")
    files = [dict(type="file", name=v) for v in ("Browser-20.2.0.json", "Browser-21.1.1.json",
                                                 "Browser-9.0.0.json", "Browser-bad.json", "other.json")]
    data = {acquisition.BROWSER_LIST: json.dumps(files).encode(),
            acquisition.BROWSER_FILES + "Browser-21.1.1.json": spec()}
    seen = []
    def download(url, **options):
        url_source.validate_url(url, **options)
        seen.append(url)
        return data[url]
    monkeypatch.setattr(acquisition, "download", download)
    with web(root, cfg) as api:
        listing = request(api, "versions", name="Browser", online=True).json()
        assert listing["preferred"] == "20.2.0"
        assert [x["version"] for x in listing["versions"]] == ["21.1.1", "20.2.0", "9.0.0"]
        assert all(x["published"] for x in listing["versions"])
        assert not cfg.catalog_dir.exists()
        response = request(api, name="Browser", version="21.1.1")
        assert response.json()["keywords"] == 1
        assert api.get("/api/libraries").json()["dependencies"][0]["override"]
    with web(root, cfg) as api:
        assert api.get("/api/libraries").json()["active"][0]["version"] == "21.1.1"
        assert request(api, name="Browser", version="21.1.1").json()["status"] == "ready"
        for raw in [spec("Other", "20.2.0"), spec(), spec(version="20.2.0", keywords=[])]:
            data[acquisition.BROWSER_FILES + "Browser-20.2.0.json"] = raw
            assert request(api, name="Browser", version="20.2.0").status_code == 422
        assert api.get("/api/libraries").json()["active"][0]["version"] == "21.1.1"
    assert seen.count(acquisition.BROWSER_FILES + "Browser-21.1.1.json") == 1
    assert len(load(cfg.catalog_dir)) == 1


@pytest.mark.parametrize("name,package,version", [
    ("Browser", "other", "2.0"), ("../bad", "xyz", "1.0"), ("Remote", "", "7.0"),
    ("Custom", "bad/pkg", "1.0"), ("Browser", "", "latest"), ("Browser", "", "1.0;echo"),
    ("Browser", "", "1.0/../x"), ("Browser", "", ""), ("Custom", "", "1.0")])
def test_bad_identity_does_not_write(tmp_path, monkeypatch, name, package, version):
    root, cfg = setup_project(tmp_path, monkeypatch)
    with web(root, cfg) as api:
        assert request(api, name=name, package=package, version=version).status_code == 422
    assert not cfg.catalog_dir.exists()


def test_package_releases_and_wheel_without_execution(tmp_path, monkeypatch):
    root, cfg = setup_project(tmp_path, monkeypatch)
    raw = BytesIO()
    with ZipFile(raw, "w") as archive:
        archive.writestr("lib/MyLib.json", spec("MyLib", "2.0"))
        archive.writestr("lib/__init__.py", 'raise RuntimeError("never imported")')
    wheel = raw.getvalue()
    url = "https://files.pythonhosted.org/a/mylib-2.0-py3-none-any.whl"
    row = dict(url=url, size=len(wheel), packagetype="bdist_wheel", digests={"sha256": "bad"})
    data = {acquisition.PYPI + "my-lib/json": dict(releases={"2.0": [{}], "3.0rc1": [{}],
                                                            "4.0": [{"yanked": True}], "5.0": []}),
            acquisition.PYPI + "my-lib/2.0/json": dict(info=dict(name="my_lib", version="2.0"), urls=[row])}
    def download(url, **options):
        url_source.validate_url(url, **options)
        return wheel if url not in data else json.dumps(data[url]).encode()
    monkeypatch.setattr(acquisition, "download", download)
    with web(root, cfg) as api:
        args = dict(name="MyLib", package="my_lib")
        listing = request(api, "versions", online=True, **args).json()
        assert [i["version"] for i in listing["versions"]] == ["2.0"]
        assert not listing["preferred"] and not listing["versions"][0]["published"]
        assert request(api, version="2.0", **args).status_code == 422
        assert not cfg.catalog_dir.exists()
        row["digests"]["sha256"] = sha256(wheel).hexdigest()
        assert request(api, version="2.0", **args).json()["status"] == "ready"
    assert load(cfg.catalog_dir)[0].package == "my-lib"
    assert not list(tmp_path.rglob("__init__.py"))


def test_generation_is_opt_in_and_no_ghost(tmp_path, monkeypatch):
    root, cfg = setup_project(tmp_path, monkeypatch)
    monkeypatch.setattr(acquisition, "_wheel", lambda *args: None)
    args = dict(name="AppiumLibrary", version="2.0.0")
    with web(root, cfg, stop=lambda: None) as api:
        token = api.get("/api/workspace?compact=true").json()["stop_token"]
        assert request(api, **args).json()["status"] == "no_export"
        assert request(api, generate=True, **args).status_code == 403
        assert api.post("/api/import/acquire", json=dict(generate=True, **args),
                        headers={**HEADERS, "x-rf-rag-session": token}).status_code == 422
    assert not cfg.catalog_dir.exists()
    with web(root, cfg, stop=lambda: None, allow_libdoc=("AppiumLibrary",)) as api:
        token = api.get("/api/workspace?compact=true").json()["stop_token"]
        headers = {**HEADERS, "x-rf-rag-session": token}
        from contextlib import nullcontext
        def interpreter(python, rf, packages, *, wheels_only):
            assert not python and rf == "7.5.1" and packages == ["robotframework-appiumlibrary==2.0.0"]
            assert wheels_only
            return nullcontext(Path("python"))
        def run(cmd, cwd, timeout=60):
            if "-c" in cmd:
                return b'["7.5.1", {"robotframework-appiumlibrary":"2.0.0"}]'
            Path(cmd[-1]).write_bytes(spec("AppiumLibrary", "2.0.0"))
            return b""
        monkeypatch.setattr(capture, "interpreter", interpreter)
        monkeypatch.setattr(capture, "_run", run)
        response = api.post("/api/import/acquire", json=dict(generate=True, **args), headers=headers)
        assert response.json()["status"] == "ready"
    assert len(load(cfg.catalog_dir)) == 1
    assert workspace(root, cfg).dependencies[0]["availability"]["installation"] == "unknown"


def target(root, version=None, *, isolated=True):
    exe = root / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text("must not be executed")
    (root / "pyvenv.cfg").write_text("include-system-site-packages = " + str(not isolated))
    site = root / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    if version:
        package = site / "robotframework_browser.dist-info"
        package.mkdir(exist_ok=True)
        (package / "METADATA").write_text("Name: robotframework-browser\nVersion: " + version + "\n")
    return exe


@pytest.mark.parametrize("version,imported,isolated,state,action,new", [
    ("21.1.1", True, True, "installed", "reuse", False),
    ("21.1.1", False, True, "installed", "add_import", False),
    ("20.0.0", True, True, "different_version", "change_version", False),
    (None, True, True, "not_installed", "install_declared", False),
    (None, False, True, "not_installed", "add_dependency", True),
    (None, False, False, "unknown", "verify_environment", None)])
def test_llm_evidence_is_not_stored_in_catalog(tmp_path, monkeypatch, version, imported, isolated, state, action, new):
    root, cfg = setup_project(tmp_path, monkeypatch)
    if imported:
        (root / "suite.robot").write_text("*** Settings ***\nLibrary    Browser    AS    Shop\n")
    exe = target(tmp_path / "target", version, isolated=isolated)
    monkeypatch.setenv("RF_RAG_TARGET_PYTHON", str(exe))
    assert inspect_target(exe).version("robotframework-browser") == version
    monkeypatch.setattr(acquisition, "download", lambda *a, **k: spec())
    with web(root, Settings()) as api:
        assert request(api, name="Browser", version="21.1.1").json()["status"] == "ready"
        dep = api.get("/api/libraries").json()["dependencies"][0]
        info = dep["availability"]
        assert info["installation"] == state and info["dependency_action"] == action
        assert info["project_imported"] is imported and info["new_dependency"] is new
    with TestClient(create_app()) as api:
        args = dict(mode="text", root=str(root), q="New Page", include_catalog=True)
        hit = api.get("/search", params=args).json()["results"][0]
        assert hit["metadata"]["availability"] == info
        assert bool(api.get("/search", params={**args, "installed_only": True}).json()["results"]) == (state == "installed")
        context = api.get("/context/full", params=dict(root=str(root), id=hit["id"])).json()
        assert context["definition"]["availability"] == info
    assert "availability" not in next(cfg.catalog_dir.glob("*.snapshot.json")).read_text()
    assert workspace(root, cfg).availability["browser", "21.1.1"]["installation"] == "unknown"


def test_cli_cache_only_and_local_version(tmp_path, monkeypatch):
    root, cfg = setup_project(tmp_path, monkeypatch)
    runner = CliRunner()
    monkeypatch.setattr(acquisition, "download", lambda *a, **k: spec())
    args = ["catalog", "fetch", "Browser", "--root", str(root), "--version", "21.1.1"]
    assert runner.invoke(cli, args + ["--cache-only"]).exit_code == 0
    assert read_policy(cfg.catalog_dir, root) is None
    assert runner.invoke(cli, args).exit_code == 0
    assert read_policy(cfg.catalog_dir, root).selected["browser"] == "21.1.1"
    local = root / "LocalLib.py"
    local.write_text("def example(): pass")
    exe = target(tmp_path / "venv")
    local_args = ["catalog", "fetch", "LocalLib", "--root", str(root), "--version", "1.3",
                  "--local-file", str(local), "--python", str(exe)]
    assert runner.invoke(cli, local_args).exit_code != 0
    def run(cmd, cwd, timeout=60):
        if "-c" in cmd:
            return b'["7.5.1", {}]'
        Path(cmd[-1]).write_bytes(spec("LocalLib", ""))
        return b""
    monkeypatch.setattr(capture, "_run", run)
    assert runner.invoke(cli, local_args + ["--trusted"]).exit_code == 0
    assert read_policy(cfg.catalog_dir, root).selected["locallib"] == "1.3"


def test_custom_allowlist_is_distribution_scoped(tmp_path, monkeypatch):
    root, cfg = setup_project(tmp_path, monkeypatch)
    with web(root, cfg, stop=lambda: None, allow_libdoc=("MyLib=my-pkg", "standard")) as api:
        assert request(api, "versions", name="MyLib", package="my_pkg").json()["generate"]
        assert not request(api, "versions", name="MyLib", package="different").json()["generate"]
        assert request(api, "versions", name="standard").json()["generate"]
        assert not request(api, "versions", name="BuiltIn").json()["generate"]
        token = api.get("/api/workspace?compact=true").json()["stop_token"]
        bad = dict(name="MyLib", package="different", version="1.0", generate=True)
        assert api.post("/api/import/acquire", json=bad,
                        headers={**HEADERS, "x-rf-rag-session": token}).status_code == 422
    assert not cfg.catalog_dir.exists()


def test_reference_no_network_and_unknown_target(tmp_path, monkeypatch):
    root, cfg = setup_project(tmp_path, monkeypatch)
    with web(root, cfg) as api:
        assert request(api, name="standard", version="6.1.1").json()["status"] == "no_export"
        assert not cfg.catalog_dir.exists()
        assert request(api, name="standard", version="7.5.1").json()["keywords"] == 329
    graph = workspace(root, cfg)
    assert len(graph.catalogs) == 11 and not load(cfg.catalog_dir)
    assert graph.availability["builtin", "7.5.1"]["new_dependency"] is None


def test_toml_keeps_venv_interpreter_path(tmp_path, monkeypatch):
    exe = target(tmp_path / "venv", "21.1.1")
    cfg = tmp_path / "rf-rag.toml"
    cfg.write_text('[catalog]\ntarget_python = "venv/Scripts/python.exe"\n')
    monkeypatch.setenv("RF_RAG_CONFIG", str(cfg))
    monkeypatch.delenv("RF_RAG_TARGET_PYTHON", raising=False)
    assert Settings().target_python == exe
    assert inspect_target(Settings().target_python).version("robotframework-browser") == "21.1.1"
