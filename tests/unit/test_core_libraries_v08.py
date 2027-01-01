"""Standard library subsets, discovery and one-click import. No package installation or internet."""
from contextlib import nullcontext
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from rf_rag import import_library, open_workspace
from rf_rag.analysis import acquisition, capture
from rf_rag.analysis.profiles import PACKAGES, REPOSITORIES, RF_REFERENCE, reference
from rf_rag.api.server import create_app
from rf_rag.config.settings import Settings
from rf_rag.web.app import create_web

BASE = "http://127.0.0.1:8767"
HEADERS = {"origin": BASE, "x-rf-rag": "1"}


@pytest.fixture
def project(tmp_path, monkeypatch):
    root, store = tmp_path / "project", tmp_path / "catalog"
    root.mkdir()
    monkeypatch.setenv("RF_RAG_CATALOG_DIR", str(store))
    monkeypatch.delenv("RF_RAG_TARGET_PYTHON", raising=False)
    monkeypatch.delenv("RF_RAG_LIBDOC_TOKEN", raising=False)
    monkeypatch.setattr(acquisition, "download", lambda *a, **k: pytest.fail("unexpected network"))
    return root, Settings(catalog_dir=store)


def web(project):
    return TestClient(create_web(*project, stop=lambda: None), base_url=BASE)


def request(api, action="acquire", **payload):
    return api.post("/api/import/" + action, json=payload, headers=HEADERS)


def test_select_and_import_all_without_rf(project):
    root, cfg = project
    with web(project) as api:
        listing = request(api, "versions", name="standard").json()
        assert listing["preferred"] == RF_REFERENCE
        item = next(v for v in listing["versions"] if v["version"] == RF_REFERENCE)
        assert item["cached"] and len(item["counts"]) == 11 and sum(item["counts"].values()) == 329
        assert "Remote" not in item["counts"]
        subset = request(api, name="standard", version=RF_REFERENCE, libraries=["BuiltIn", "Collections"])
        assert subset.json()["keywords"] == 152
        assert {lib["name"] for lib in api.get("/api/libraries").json()["active"]} == {"BuiltIn", "Collections"}
        assert request(api, name="standard", version=RF_REFERENCE).json()["keywords"] == 329
    graph = open_workspace(root, config=cfg)
    assert {lib.name for lib in graph.graph.catalogs} == set(item["counts"])
    assert graph.search("Append To List", kind="library", library="Collections")["items"]


def test_python_and_rest_share_subset(project):
    root, cfg = project
    result = import_library("standard", RF_REFERENCE, root=root, config=cfg, libraries=["String"])
    assert result["keywords"] == 32
    with TestClient(create_app()) as api:
        body = dict(root=str(root), name="standard", version=RF_REFERENCE, libraries=["DateTime"])
        assert api.post("/catalogs/import", json=body).json()["keywords"] == 8
        assert api.post("/catalogs/import", json=dict(body, libraries=["Remote"])).status_code == 422
    assert {c.name for c in open_workspace(root, config=cfg).graph.catalogs} == {"String", "DateTime"}


@pytest.mark.parametrize("names", [[], ["Remote"], ["Browser"], ["BuiltIn", "BuiltIn"], ["../String"]])
def test_bad_subset_is_not_a_full_import(project, names):
    root, cfg = project
    with web(project) as api:
        assert request(api, name="standard", version=RF_REFERENCE, libraries=names).status_code == 422
        assert request(api, name="Browser", version="21.1.1", libraries=["String"]).status_code == 422
    assert not cfg.catalog_dir.exists()


def test_version_specific_core_is_atomic(project, monkeypatch):
    root, cfg = project
    version = "6.1.1"
    monkeypatch.setattr(capture, "interpreter", lambda *a, **k: nullcontext(Path("rf")))
    monkeypatch.setattr(capture, "_run", lambda *a, **k: b'["BuiltIn","String","Reserved","Remote"]')
    calls = []

    def collect(exe, names):
        calls.append(set(names))
        libs = [c.model_copy(update={"version": version}) for c in reference() if c.name in names]
        return dict(robotframework=version, missing=[], libraries=libs)

    monkeypatch.setattr(capture, "capture", collect)
    args = dict(root=root, config=cfg, trusted=True)
    with pytest.raises(ValueError, match="unavailable"):
        import_library("standard", version, libraries=["String", "Easter"], **args)
    assert not calls and not cfg.catalog_dir.exists()
    import_library("standard", version, libraries=["String"], **args)
    assert calls == [{"String"}]
    with web(project) as api:
        listing = request(api, "versions", name="standard").json()
        item = next(v for v in listing["versions"] if v["version"] == version)
        assert not item["cached"] and item["counts"] == {"String": 32}
        assert request(api, name="standard", version=version).json()["status"] == "no_export"
    assert import_library("standard", version, **args)["keywords"] == 141
    assert calls[-1] == {"BuiltIn", "String"}
    assert {lib.version for lib in open_workspace(root, config=cfg).graph.catalogs} == {version}


def test_mapped_quick_import_respects_pins_and_never_executes(project, monkeypatch):
    root, cfg = project
    (root / "requirements.txt").write_text("robotframework-browser==20.2.0\n")
    seen = []

    def download(url, **options):
        seen.append(url)
        if url == acquisition.BROWSER_LIST:
            return json.dumps([dict(type="file", name=f"Browser-{v}.json") for v in ("21.1.1", "20.2.0")]).encode()
        assert url == acquisition.BROWSER_FILES + "Browser-20.2.0.json"
        return json.dumps(dict(name="Browser", version="20.2.0", keywords=[dict(name="New Page", doc="Open", args=[])])).encode()

    monkeypatch.setattr(acquisition, "download", download)
    monkeypatch.setattr(capture, "interpreter", lambda *a, **k: pytest.fail("unexpected execution"))
    with web(project) as api:
        assert request(api, name="Browser", latest=True, version="21.1.1").status_code == 422
        assert request(api, name="Browser", latest=True, generate=True).status_code == 403
        assert request(api, name="MongoDBLibrary", latest=True).status_code == 422
        result = request(api, name="Browser", latest=True).json()
        assert result["status"] == "ready" and result["libraries"][0]["version"] == "20.2.0"
    assert seen == [acquisition.BROWSER_FILES + "Browser-20.2.0.json"]


def test_quick_import_is_passive_and_excludes_prereleases(project, monkeypatch):
    releases = {"4.0rc1": [{}], "3.0": [{"yanked": True}], "2.0": [{}], "1.5": [{}]}
    monkeypatch.setattr(acquisition, "_json", lambda url: {"releases": releases})
    monkeypatch.setattr(acquisition, "fetch", lambda *a, **k: None if not k["trusted"] else pytest.fail())
    with web(project) as api:
        result = request(api, name="RequestsLibrary", latest=True).json()
        assert result["version"] == "2.0" and result["status"] == "no_export"
    assert not project[1].catalog_dir.exists()


def test_directory_uses_import_names_not_repository_names():
    assert PACKAGES["ConfluentKafkaLibrary"] == "robotframework-confluentkafkalibrary"
    assert PACKAGES["RobotKafkaLibrary.Producer"] == PACKAGES["RobotKafkaLibrary.Consumer"] == "robot-kafka-library"
    assert PACKAGES["SapGuiLibrary"] == "robotframework-sapguilibrary"
    assert PACKAGES["SapEccLibrary"] == PACKAGES["SapFioriLibrary"] == PACKAGES["SapApiLibrary"]
    assert REPOSITORIES["SeleniumScreenshots"] == "MarketSquare/robotframework-seleniumscreenshots"
    assert "AssertionEngine" not in PACKAGES
