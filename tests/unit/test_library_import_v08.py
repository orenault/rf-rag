"""One acquisition path for Python, API and web. No remote network and no install."""
from contextlib import nullcontext
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest

from rf_rag import import_library, open_workspace
from rf_rag.analysis import acquisition, capture, directory
from rf_rag.analysis.catalog import load
from rf_rag.analysis.profiles import profile_list, PACKAGES
from rf_rag.api.server import create_app
from rf_rag.config.settings import Settings
from rf_rag.index.url_source import MARKETSQUARE
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}
MONGO = dict(name="MongoDBLibrary", version="3.2")
PACKAGE = "robotframework-mongodb-library"


@pytest.fixture
def project(tmp_path, monkeypatch):
    root, store = tmp_path / "empty", tmp_path / "catalog"
    root.mkdir()
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(store))
    monkeypatch.delenv("RF_RAG_TARGET_PYTHON", raising=False)
    monkeypatch.delenv("RF_RAG_LIBDOC_TOKEN", raising=False)
    monkeypatch.setattr(acquisition, "download", lambda *a, **k: pytest.fail("unexpected network"))
    return root, Settings(catalog_dir=store)


def fixture_release(monkeypatch, files, *, suffix=".whl", version="3.2", package=PACKAGE):
    blob = BytesIO()
    if suffix == ".tar.gz":
        with tarfile.open(fileobj=blob, mode="w:gz") as archive:
            for path, data in files.items():
                member = tarfile.TarInfo(path)
                member.size = len(data)
                archive.addfile(member, BytesIO(data))
    else:
        with ZipFile(blob, "w") as archive:
            for path, data in files.items():
                archive.writestr(path, data)
    raw = blob.getvalue()
    filename = package + "-" + version + suffix
    url = "https://files.pythonhosted.org/a/" + filename
    item = dict(url=url, size=len(raw), filename=filename, digests={"sha256": sha256(raw).hexdigest()},
                packagetype="bdist_wheel" if suffix == ".whl" else "sdist")
    meta = dict(info=dict(name=package, version=version), urls=[item])
    def download(address, **kwargs):
        if address == url:
            return raw
        assert address == f"{acquisition.PYPI}{package}/{version}/json"
        return json.dumps(meta).encode()
    monkeypatch.setattr(acquisition, "download", download)
    return item


@pytest.mark.parametrize("suffix", [".whl", ".zip", ".tar.gz"])
def test_passive_without_libdoc(project, monkeypatch, suffix):
    root, cfg = project
    prefix = "" if suffix == ".whl" else "dist-3.2/src/"
    fixture_release(monkeypatch, {
        prefix + "MongoDBLibrary/__init__.py": b"from .database import MongoDBLibrary\nraise SystemExit()",
        prefix + "MongoDBLibrary/database.py": b"""
class MongoDBLibrary:
    def find_document(self, collection, *, limit=1):
        '''Search a database collection.'''
        raise SystemExit()
    @not_keyword
    def internal(self): pass
    def _hidden(self): pass
""",
        "setup.py": b"raise SystemExit()",
    }, suffix=suffix)
    monkeypatch.setattr(capture, "interpreter", lambda *a, **k: pytest.fail("unexpected collector"))
    result = import_library(**MONGO, root=root, config=cfg)
    assert result["keywords"] == 1
    assert result["libraries"][0]["origin"] == "static"
    assert result["libraries"][0]["availability"]["installation"] == "unknown"
    assert load(cfg.catalog_dir)[0].version == "3.2"
    assert not list(root.iterdir())
    assert open_workspace(root, config=cfg).search("database")["items"][0]["name"] == "Find Document"
    monkeypatch.setattr(acquisition, "download", lambda *a, **k: pytest.fail("must reuse cache"))
    with TestClient(create_app()) as api:
        res = api.post("/catalogs/import", json=dict(**MONGO, root=str(root)))
        assert res.status_code == 200 and res.json()["keywords"] == 1
        hits = api.get("/search", params=dict(mode="text", include_catalog=True, q="collection", root=str(root)))
        meta = hits.json()["results"][0]["metadata"]
        assert meta["origin"] == "static" and meta["arguments"] == ["collection", "*", "limit=1"]
        assert meta["availability"]["package"] == PACKAGE
        ctx = api.get("/context/full", params=dict(name="Find Document", root=str(root))).json()
        assert ctx["definition"]["origin"] == "static"


@pytest.mark.parametrize("source", [
    b"class MongoDBLibrary:\n def get_keyword_names(self): return []\n def work(self): pass",
    b"__version__='3.1'\ndef work(): pass",
    b"def _internal(): pass",
    b"ROBOT_AUTO_KEYWORDS=False\ndef internal(): pass",
])
def test_no_ghost_for_unsupported_source(project, monkeypatch, source):
    root, cfg = project
    fixture_release(monkeypatch, {"MongoDBLibrary/__init__.py": source})
    with TestClient(create_app()) as api:
        assert api.post("/catalogs/import", json=dict(**MONGO, root=str(root))).status_code == 422
    assert not cfg.catalog_dir.exists()


def test_web_single_click_and_upgrade(project, monkeypatch):
    root, cfg = project
    fixture_release(monkeypatch, {"MongoDBLibrary.py": b"def insert_document(collection, document): pass"})
    with TestClient(create_web(root, cfg, stop=lambda: None), base_url=BASE) as api:
        token = api.get("/api/workspace?compact=true").json()["stop_token"]
        headers = {**HEADERS, "x-rf-rag-session": token}
        url = "/api/import/acquire"
        assert api.post(url, json=MONGO, headers=HEADERS).json()["keywords"] == 1
        assert api.get("/api/libraries").json()["active"][0]["origin"] == "static"
        body = dict(**MONGO, generate=True, consent=PACKAGE+"==3.2")
        assert api.post(url, json=body, headers=HEADERS).status_code == 403
        assert api.post(url, json={**body, "consent": PACKAGE+"==3.1"}, headers=headers).status_code == 422
        def fake_interpreter(python, rf, packages, *, wheels_only):
            assert not python and rf == "7.5.1" and packages == [PACKAGE+"==3.2"]
            assert wheels_only
            return nullcontext(Path("python"))
        def run(cmd, cwd, timeout=60):
            if "-c" in cmd:
                return json.dumps(["7.5.1", {PACKAGE:"3.2"}]).encode()
            Path(cmd[-1]).write_text(json.dumps({**MONGO, "keywords":[{"name":"Insert Document"},
                                                                      {"name":"Find Document"}]}))
            return b""
        monkeypatch.setattr(capture,"interpreter",fake_interpreter)
        monkeypatch.setattr(capture,"_run",run)
        result = api.post(url, json=body, headers=headers)
        assert result.status_code == 200 and result.json()["keywords"] == 2
        assert api.get("/api/libraries").json()["active"][0]["origin"] == "libdoc"
    assert len(load(cfg.catalog_dir)) == 1 and load(cfg.catalog_dir)[0].origin == "libdoc"


def test_api_needs_explicit_local_capability(project, monkeypatch):
    root, cfg = project
    payload = dict(**MONGO, root=str(root), trusted=True)
    secret = "z" * 40
    with TestClient(create_app(), client=("127.0.0.1", 5555)) as api:
        assert api.post("/catalogs/import", json=payload).status_code == 403
        monkeypatch.setenv("RF_RAG_LIBDOC_TOKEN",secret)
        assert api.post("/catalogs/import", json=payload).status_code == 403
        monkeypatch.setattr(acquisition, "fetch", lambda *a, **k: None)
        assert api.post("/catalogs/import", json=payload, headers={"X-RF-RAG-Libdoc-Token":secret}).status_code == 422
    with TestClient(create_app(), client=("192.0.2.1", 1234)) as api:
        assert api.post("/catalogs/import", json=payload, headers={"X-RF-RAG-Libdoc-Token":secret}).status_code == 403
    assert not cfg.catalog_dir.exists()


def test_directory_and_paginated_market(project, monkeypatch):
    root, cfg = project
    profiles = profile_list()
    assert {"standard", "kafka", "sap", "selenium", "playwright"} <= profiles.keys()
    assert all(not name.startswith("RPA.") and not pkg.startswith("rpaframework")
               for name, pkg in PACKAGES.items())
    assert PACKAGES["OpenApiDriver"] == PACKAGES["OpenApiLibCore"] == "robotframework-openapitools"
    assert PACKAGES["MongoDBLibrary"] == PACKAGE and "robocop" not in PACKAGES
    def download(url, *, require_suffix, market_page):
        assert url == MARKETSQUARE and not require_suffix
        names = [f"project-{i}" for i in range(100)] if market_page == 1 else ["robotframework-openapitools"]
        return json.dumps([dict(full_name="MarketSquare/"+name, name=name) for name in names]).encode()
    monkeypatch.setattr(directory,"download",download)
    with TestClient(create_web(root,cfg),base_url=BASE) as api:
        result = api.post("/api/import/marketsquare", json={}, headers=HEADERS).json()
        assert len(result) == 101 and result[0]["libraries"] == []
        assert result[-1]["libraries"] == ["OpenApiLibCore", "OpenApiDriver"]
        assert api.post("/api/import/marketsquare", json={}).status_code == 403
    assert not cfg.catalog_dir.exists()


def test_installed_when_offline(project, tmp_path):
    root, cfg = project
    target = tmp_path / "venv"
    exe = target / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    (target / "pyvenv.cfg").write_text("include-system-site-packages=false")
    site = target / "Lib" / "site-packages"
    dist = site / "robotframework_mongodb_library-3.2.dist-info"
    dist.mkdir(parents=True)
    (dist / "METADATA").write_text("Name: robotframework-mongodb-library\nVersion: 3.2\n")
    (dist / "RECORD").write_text("MongoDBLibrary.py,,\n../../other.py,,\n")
    (site / "MongoDBLibrary.py").write_text("raise SystemExit()\ndef read_collection(name): pass")
    cfg = cfg.model_copy(update={"target_python":exe})
    result = import_library(**MONGO, root=root, config=cfg)
    assert result["libraries"][0]["availability"]["dependency_action"] == "add_import"
    assert result["libraries"][0]["origin"] == "static"
    assert result["libraries"][0]["source"].startswith("venv:")


def test_explicit_allowlist_restricts_generation(project):
    root, cfg = project
    with TestClient(create_web(root, cfg, stop=lambda: None, allow_libdoc=("Browser",)),base_url=BASE) as api:
        token = api.get("/api/workspace?compact=true").json()["stop_token"]
        headers = {**HEADERS, "x-rf-rag-session": token}
        body = dict(**MONGO, generate=True, consent=PACKAGE+"==3.2")
        assert api.post("/api/import/acquire", json=body,headers=headers).status_code == 422
        assert not api.post("/api/import/versions", json=MONGO,headers=headers).json()["can_generate"]
    assert not cfg.catalog_dir.exists()
