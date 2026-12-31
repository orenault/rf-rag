"""Exercise installed entry points and the public API without external services."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from rf_rag.api.server import create_app
from rf_rag.config.settings import Settings
from rf_rag.plugins import BasePluginIndexer, PluginDocument
from rf_rag.plugins import registry
from rf_rag.plugins.registry import PluginError, PluginRegistry


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("RF_RAG_CONFIG", raising=False)
    monkeypatch.delenv("RF_RAG_ENABLED_PLUGINS", raising=False)
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "native.robot").write_text("*** Keywords ***\nOpen Session\n    Log    OK\n", encoding="utf-8")
    (root / "notes.txt").write_text("Sign in\nCheck Login\n", encoding="utf-8")
    return root


@pytest.fixture
def installed(workspace, monkeypatch):
    """Use a real dist-info entry point in a temporary Python environment."""
    site = workspace.parent / "installed"
    info = site / "sample-1.0.dist-info"
    info.mkdir(parents=True)
    (info / "entry_points.txt").write_text(
        "[rf_rag.plugins]\nnotes = rf_sample_notes:Notes\nunused = not_installed:Broken\n",
        encoding="utf-8",
    )
    (site / "rf_sample_notes.py").write_text("""
from pathlib import Path
from rf_rag.plugins import BasePluginIndexer, PluginDocument

class Notes(BasePluginIndexer):
    name = "notes"

    def can_index(self, path_or_url):
        return (Path(path_or_url) / "notes.txt").is_file()

    def index(self, path_or_url):
        source = Path(path_or_url) / "notes.txt"
        first, second = source.read_text(encoding="utf-8").splitlines()
        return [
            PluginDocument("keyword", first, "notes.txt", "Authenticate", 1, ("Open Session",)),
            PluginDocument("testcase", second, source, lineno=2),
        ]
""", encoding="utf-8")
    monkeypatch.syspath_prepend(str(site))
    monkeypatch.delitem(sys.modules, "rf_sample_notes", raising=False)
    yield
    sys.modules.pop("rf_sample_notes", None)


def test_no_implicit_discovery(workspace, monkeypatch):
    monkeypatch.setattr(registry, "entry_points", lambda **kwargs: pytest.fail("No plugins enabled"))
    with TestClient(create_app()) as api:
        result = api.post("/index/local", json={"root": str(workspace)}).json()
    assert result["keywords_indexed"] == 1 and result["testcases_indexed"] == 0


def test_installed_plugin_and_environment_override(workspace, installed, monkeypatch):
    (workspace.parent / "rf-rag.toml").write_text('[plugins]\nenabled = ["notes"]\n', encoding="utf-8")
    assert Settings().enabled_plugins == ("notes",)
    with TestClient(create_app()) as api:
        params = {"root": str(workspace)}
        result = api.post("/index/local", json=params).json()
        assert result["keywords_indexed"] == 2 and result["testcases_indexed"] == 1
        assert {"name": "Sign in", "kind": "plugin", "parent": "notes"} in result["keywords"]
        assert result["testcases"] == [{"name": "Check Login", "suite": "notes"}]
        [kw] = api.get("/keywords", params={**params, "kind": "plugin"}).json()
        assert kw["path"] == str(workspace / "notes.txt") and kw["lineno"] == 1
        assert kw["documentation"] == "Authenticate"
        [hit] = api.get("/search", params={**params, "mode": "text", "q": "Authenticate"}).json()["results"]
        assert hit["metadata"]["name"] == "Sign in" and hit["match"] == "documentation"
        context = api.get("/context/keyword", params={**params, "name": "sign_in"}).json()
        assert context["calls"] == ["Open Session"]
        monkeypatch.setenv("RF_RAG_ENABLED_PLUGINS", "[]")
        assert api.get("/keywords", params={**params, "kind": "plugin"}).json() == []
        assert api.get("/tests", params=params).json() == []


def test_can_index_skips_unsupported_workspaces(workspace, installed):
    (workspace / "notes.txt").unlink()
    assert PluginRegistry.discover(("notes",)).index(workspace) == []


@pytest.mark.parametrize("names", [["bad.name"], [""], ["a", "a"], ["../other"], ["bad name"]])
def test_invalid_plugin_configuration(names):
    with pytest.raises(ValidationError, match="enabled_plugins"):
        Settings(enabled_plugins=names)


def test_abstract_indexer_and_duplicates(workspace, installed):
    with pytest.raises(TypeError):
        BasePluginIndexer()
    from rf_sample_notes import Notes
    plugins = PluginRegistry()
    plugins.register(Notes())
    with pytest.raises(PluginError, match="Duplicate"):
        plugins.register(Notes())
    with pytest.raises(PluginError, match="BasePluginIndexer"):
        plugins.register(object())


@pytest.mark.parametrize("name", ["missing", "unused"])
def test_failed_discovery_returns_controlled_errors(workspace, installed, monkeypatch, name):
    monkeypatch.setenv("RF_RAG_ENABLED_PLUGINS", json.dumps([name]))
    with TestClient(create_app()) as api:
        params = {"root": str(workspace)}
        for path, query in [
            ("/keywords", {}), ("/tests", {}), ("/context/keyword", {"name": "Login"}),
            ("/search", {"mode": "text", "q": "Login"}),
        ]:
            response = api.get(path, params={**params, **query})
            assert response.status_code == 503 and name in response.json()["detail"]
        response = api.post("/index/local", json=params)
        assert response.status_code == 503 and name in response.json()["detail"]
        stream = api.post("/index/local?progress=true", json=params)
        events = [json.loads(row) for row in stream.text.splitlines()]
        assert events[-1] == {"status": 503, "error": response.json()["detail"]}
        assert not any("result" in event for event in events)


def test_duplicate_entry_points_are_rejected_before_import(monkeypatch):
    point = Mock()
    point.name = "notes"
    monkeypatch.setattr(registry, "entry_points", lambda **kwargs: [point, point])
    with pytest.raises(PluginError, match="Multiple entry points"):
        PluginRegistry.discover(("notes",))
    point.load.assert_not_called()


@pytest.mark.parametrize("doc", [
    PluginDocument("keyword", "A", "../outside.txt"),
    PluginDocument("keyword", "A", "absent.txt"),
    PluginDocument("keyword", " ", "notes.txt"),
    PluginDocument("keyword", "A", "notes.txt", lineno=0),
    PluginDocument("keyword", "A", "notes.txt", calls=("   ",)),
    PluginDocument("testcase", "A", "notes.txt", calls=("Log",)),
    PluginDocument("other", "A", "notes.txt"),
    object(),
])
def test_bad_documents_do_not_reach_the_index(workspace, monkeypatch, doc):
    (workspace.parent / "outside.txt").touch()
    point = Mock()
    point.name = "bad"
    plugin = Mock(spec=BasePluginIndexer)
    plugin.name = "bad"
    plugin.can_index.return_value = True
    plugin.index.return_value = [doc]
    point.load.return_value = plugin
    monkeypatch.setattr(registry, "entry_points", lambda **kwargs: [point])
    monkeypatch.setenv("RF_RAG_ENABLED_PLUGINS", '["bad"]')
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "true")
    with TestClient(create_app()) as api:
        response = api.post("/index/local", json={"root": str(workspace)})
        assert response.status_code == 503
        assert response.json() == {"detail": "Plugin 'bad' could not index this workspace."}


def test_plugin_errors_do_not_disclose_the_underlying_message(workspace, installed, monkeypatch):
    monkeypatch.setenv("RF_RAG_ENABLED_PLUGINS", '["notes"]')
    (workspace / "notes.txt").write_text("private text", encoding="utf-8")
    with TestClient(create_app()) as api:
        response = api.post("/index/local", json={"root": str(workspace)})
    assert response.status_code == 503 and "private text" not in response.text


def test_reindex_removes_disabled_plugin_vectors_but_keeps_rf(workspace, installed, monkeypatch):
    from rf_rag.rag import search

    embedder = Mock()
    embedder.embed.side_effect = lambda texts: [[1.0, 0.0] for _ in texts]
    monkeypatch.setattr(search, "create_embedder", lambda settings: embedder)
    monkeypatch.setattr(search, "COLLECTION_NAME", "rf-rag-plugins-test")
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "true")
    monkeypatch.setenv("RF_RAG_ENABLED_PLUGINS", '["notes"]')
    from chromadb import EphemeralClient
    from chromadb.config import Settings as ChromaSettings

    client = EphemeralClient(settings=ChromaSettings(anonymized_telemetry=False))
    monkeypatch.setattr(search, "get_chroma_client", lambda: client)
    try:
        with TestClient(create_app()) as api:
            params = {"root": str(workspace)}
            assert api.post("/index/local", json=params).status_code == 200
            query = {"q": "Sign in", "doc_type": "keyword", "limit": 1}
            [vector] = api.get("/search", params=query).json()["results"]
            [text] = api.get("/search", params={**params, **query, "mode": "text"}).json()["results"]
            assert vector["id"] == text["id"] and vector["metadata"]["kind"] == "plugin"
            monkeypatch.setenv("RF_RAG_ENABLED_PLUGINS", "[]")
            assert api.post("/index/local", json=params).status_code == 200
            [native] = api.get("/search", params=query).json()["results"]
            assert native["metadata"]["name"] == "Open Session"
            assert api.get("/search", params={"q": "Check Login", "doc_type": "testcase"}).json()["results"] == []
    finally:
        if search.COLLECTION_NAME in [item.name for item in client.list_collections()]:
            client.delete_collection(search.COLLECTION_NAME)


def test_plugin_discovery_rejects_mismatched_names_and_supports_instances(monkeypatch):
    point = Mock()
    point.name = "notes"
    plugin = Mock(spec=BasePluginIndexer)
    plugin.name = "wrong"
    point.load.return_value = plugin
    monkeypatch.setattr(registry, "entry_points", lambda **kwargs: [point])
    with pytest.raises(PluginError, match="Cannot load plugin 'notes'"):
        PluginRegistry.discover(("notes",))
    plugin.name = "notes"
    plugin.can_index.return_value = False
    assert PluginRegistry.discover(("notes",)).index(Path.cwd()) == []
    plugin.index.assert_not_called()
