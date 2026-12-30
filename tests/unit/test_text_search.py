from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from rf_rag.api.server import create_app
from rf_rag.rag import search


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    monkeypatch.delenv("RF_RAG_SEARCH_TOP_K", raising=False)
    monkeypatch.setenv("RF_RAG_SEARCH_MAX_DISTANCE", "0")
    monkeypatch.setenv("RF_RAG_EMBEDDINGS_MODEL", str(tmp_path / "missing"))
    forbidden = Mock(side_effect=AssertionError("Text search must not use a model or Chroma"))
    monkeypatch.setattr(search, "get_chroma_client", forbidden)
    monkeypatch.setattr(search, "create_embedder", forbidden)
    with TestClient(create_app()) as client:
        yield client
    forbidden.assert_not_called()


def test_text_search_from_real_workspace_without_indexing(api):
    root = Path(__file__).resolve().parents[1] / "functionnal/data/index_local/workspace"
    params = {"root": str(root), "mode": "text"}
    for query, name, match in [
        ("kw_2", "KW2", "exact_name"),
        ("First Keyword", "first_keyword", "exact_name"),
        ("Keyword from resource", "KW1", "documentation"),
        ("My Test Case", "My Test Case", "exact_name"),
    ]:
        response = api.get("/search", params={**params, "q": query})
        assert response.status_code == 200
        data = response.json()
        assert data["mode"] == "text" and data["status"] == "ready"
        assert data["filters"] == {"root": str(root.resolve())}
        [hit] = data["results"]
        assert hit["metadata"]["name"] == name and hit["match"] == match
        assert set(hit) == {"id", "metadata", "content", "match"}
        assert "_keyword_key" not in hit["metadata"]


def test_rank_filter_and_limit_are_applied_to_the_requested_workspace(api, tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (tmp_path / "outside.robot").write_text("*** Keywords ***\nLogin\n    Log    Other\n")
    (project / "suite.robot").write_text(
        "*** Keywords ***\nReset\n    [Documentation]    Restores Login\n"
        "Login Again\n    Log    Hi\nLogin\n    Log    Hello\n"
        "*** Test Cases ***\nSign In\n    [Documentation]    Login test\n    Login\n",
        encoding="utf-8",
    )
    params = {"mode": "text", "root": str(project), "q": "login"}
    results = api.get("/search", params=params).json()["results"]
    assert [(h["metadata"]["name"], h["match"]) for h in results] == [
        ("Login", "exact_name"), ("Login Again", "name"),
        ("Reset", "documentation"), ("Sign In", "documentation"),
    ]
    monkeypatch.setenv("RF_RAG_SEARCH_TOP_K", "2")
    data = api.get("/search", params=params).json()
    assert data["limit"] == 2 and data["results"] == results[:2]
    assert "max_distance" not in data["filters"]
    assert api.get("/search", params={**params, "limit": 4}).json()["results"] == results
    monkeypatch.delenv("RF_RAG_SEARCH_TOP_K")
    assert api.get("/search", params={**params, "limit": 1}).json()["results"] == results[:1]
    assert api.get("/search", params={**params, "doc_type": "testcase"}).json()["results"] == results[-1:]
    assert api.get("/search", params={**params, "doc_type": "keyword"}).json()["results"] == results[:3]


def test_text_search_reads_latest_changes_from_server_directory(api, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    params = {"mode": "text", "q": "Connexion"}
    assert api.get("/search", params=params).json()["results"] == []
    path = tmp_path / "suite.robot"
    path.write_text("*** Keywords ***\nConnexion\n    Log    Test\n", encoding="utf-8")
    [hit] = api.get("/search", params=params).json()["results"]
    assert hit["metadata"]["source"] == str(path)
    path.unlink()
    assert api.get("/search", params=params).json()["results"] == []


def test_text_search_rejects_bad_inputs_and_never_switches_modes(api, tmp_path):
    params = {"mode": "text", "root": str(tmp_path), "q": "Log"}
    for invalid in [{"q": "   "}, {"mode": "unknown"}, {"doc_type": "library"}, {"mode": "semantic"}]:
        assert api.get("/search", params={**params, **invalid}).status_code == 422
    for root in ("", str(tmp_path / "missing")):
        assert api.get("/search", params={**params, "root": root}).status_code == 400
    assert api.get("/search", params={"q": "Log"}).json() == {
        "query": "Log", "limit": 5, "filters": {}, "status": "disabled", "results": [],
    }
