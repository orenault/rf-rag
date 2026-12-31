import os
import socket
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from rf_rag.api.server import create_app
from rf_rag.config.settings import Settings
from rf_rag.embeddings.base import Embedder
from rf_rag.embeddings.factory import create_embedder
from rf_rag.embeddings.pipeline import KeywordEmbeddingPipeline
from rf_rag.embeddings.testcase_pipeline import TestCaseEmbeddingPipeline as CasePipeline
from rf_rag.index.documents import KeywordDocument, TestCaseDocument as CaseDocument
from rf_rag.rag import search


@pytest.fixture
def api(monkeypatch, tmp_path):
    def no_network(*args, **kwargs):
        pytest.fail("Unexpected network access in the RAG pipeline")

    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "true")
    monkeypatch.delenv("RF_RAG_SEARCH_TOP_K", raising=False)
    monkeypatch.delenv("RF_RAG_SEARCH_MAX_DISTANCE", raising=False)
    monkeypatch.setenv("RF_RAG_EMBEDDINGS_PROVIDER", "onnx")
    monkeypatch.setenv("RF_RAG_EMBEDDINGS_MODEL", str(tmp_path / "missing"))
    # Windows asyncio creates a loopback socket pair while starting the test client.
    # Block network access during the requests, not during event loop setup or shutdown.
    with TestClient(create_app()) as client, monkeypatch.context() as blocked:
        blocked.setattr(socket.socket, "connect", no_network)
        blocked.setattr(socket, "getaddrinfo", no_network)
        blocked.setattr(httpx, "stream", no_network)
        yield client


@pytest.fixture
def chroma(monkeypatch):
    from chromadb import EphemeralClient
    from chromadb.config import Settings as ChromaSettings

    client = EphemeralClient(settings=ChromaSettings(anonymized_telemetry=False))
    monkeypatch.setattr(search, "get_chroma_client", lambda: client)
    yield client
    if search.COLLECTION_NAME in [c.name for c in client.list_collections()]:
        client.delete_collection(search.COLLECTION_NAME)


class FixedVectors(Embedder):
    """Deterministic vectors for testing the transport, not semantic quality."""

    def embed(self, texts):
        return [[1.0, 0.0] if "login" in text.lower() else [0.0, 1.0] for text in texts]


def test_disabled_search_skips_chroma_and_keeps_the_contract(api, monkeypatch, tmp_path):
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    chroma = Mock(side_effect=AssertionError("Chroma must stay unused"))
    monkeypatch.setattr(search, "get_chroma_client", chroma)
    assert api.post("/index/local", json={"root": str(tmp_path)}).status_code == 200
    response = api.get("/search", params={"q": "Log", "doc_type": "keyword"})
    assert response.status_code == 200
    assert response.json() == {
        "query": "Log", "limit": 5, "filters": {"type": "keyword"},
        "status": "disabled", "results": [],
    }
    chroma.assert_not_called()


def test_search_before_indexing_does_not_create_a_collection(api, chroma):
    before = chroma.count_collections()
    response = api.get("/search", params={"q": "Login"})
    assert response.json()["status"] == "not_indexed"
    assert response.json()["results"] == []
    assert chroma.count_collections() == before


def test_missing_local_model_fails_without_download(api, monkeypatch, tmp_path):
    from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

    def no_runtime(*args, **kwargs):
        pytest.fail("A missing local model must be rejected before initializing ONNX Runtime")

    monkeypatch.setattr(ONNXMiniLM_L6_V2, "__init__", no_runtime)
    (tmp_path / "suite.robot").write_text("*** Keywords ***\nLogin\n    Log    hello\n")
    for folder in (tmp_path / "missing", tmp_path):
        monkeypatch.setenv("RF_RAG_EMBEDDINGS_MODEL", str(folder))
        response = api.post("/index/local", json={"root": str(tmp_path)})
        assert response.status_code == 503
        assert "RF_RAG_EMBEDDINGS_MODEL" in response.json()["detail"]


def test_pipelines_accept_iterators_and_preserve_sources(tmp_path):
    embedder = FixedVectors()
    source = tmp_path / "suite.robot"
    keyword = KeywordDocument(name="Login", source=source, content="Login")
    case = CaseDocument(name="Order", source=source, content="Order")
    for pipeline, doc in [(KeywordEmbeddingPipeline, keyword), (CasePipeline, case)]:
        [result] = pipeline(embedder).embed(iter([doc]))
        assert result.name == doc.name and result.source == source
        assert len(result.embedding) == 2
        assert doc.embedding is None


def test_index_search_filter_and_reindex(api, chroma, monkeypatch, tmp_path):
    monkeypatch.setattr(search, "create_embedder", lambda settings: FixedVectors())
    other = tmp_path / "other"
    other.mkdir()
    root = tmp_path / "workspace"
    root.mkdir()
    for path in (root / "auth.robot", root / "other.robot", other / "auth.robot"):
        path.write_text("*** Keywords ***\nLogin\n    Log    hello\n", encoding="utf-8")
    (root / "cart.robot").write_text(
        "*** Keywords ***\nBuy\n    Log    cart\n*** Test Cases ***\nOrder\n    Buy\n",
        encoding="utf-8",
    )
    for directory in (root, root, other):
        response = api.post("/index/local", json={"root": str(directory)})
        assert response.status_code == 200
    collection = chroma.get_collection(search.COLLECTION_NAME, embedding_function=None)
    assert collection.count() == 5
    response = api.get("/search", params={"q": "Login", "limit": 3, "doc_type": "keyword"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert {hit["metadata"]["source"] for hit in data["results"]} == {
        str(root / "auth.robot"), str(root / "other.robot"), str(other / "auth.robot"),
    }
    assert len({hit["id"] for hit in data["results"]}) == 3
    assert all(hit["score"] == 0.0 for hit in data["results"])
    response = api.get("/search", params={"q": "Order", "doc_type": "testcase"})
    assert [r["metadata"]["name"] for r in response.json()["results"]] == ["Order"]
    (root / "auth.robot").unlink()
    assert api.post("/index/local", json={"root": str(root)}).status_code == 200
    assert collection.count() == 4
    assert len(collection.get(where={"workspace": str(other)})["ids"]) == 1


@pytest.mark.skipif(not os.getenv("RF_RAG_TEST_MODEL"), reason="Local MiniLM not supplied")
def test_real_model_offline(api, chroma, monkeypatch, tmp_path):
    model_path = Path(os.environ["RF_RAG_TEST_MODEL"]).resolve()
    monkeypatch.setenv("RF_RAG_EMBEDDINGS_MODEL", str(model_path))
    (tmp_path / "example.robot").write_text(
        "*** Keywords ***\n"
        "Login\n    [Documentation]    Authenticate with a username and password.\n"
        "    Log    hello\n"
        "Open Shopping Cart\n    [Documentation]    Display items selected for purchase.\n"
        "    Log    hello\n"
        "*** Test Cases ***\nVerify Login\n    Login\n",
        encoding="utf-8",
    )
    response = api.post("/index/local", json={"root": str(tmp_path)})
    assert response.status_code == 200, response.text
    assert len(create_embedder(Settings()).embed(["Login"])[0]) == 384
    for query, expected in [("sign in using credentials", "Login"), ("show basket", "Open Shopping Cart")]:
        result = api.get("/search", params={"q": query, "doc_type": "keyword", "limit": 1})
        assert result.status_code == 200
        assert result.json()["results"][0]["metadata"]["name"] == expected


def test_server_search_defaults_and_explicit_limit(api, chroma, monkeypatch, tmp_path):
    monkeypatch.setattr(search, "create_embedder", lambda settings: FixedVectors())
    (tmp_path / "suite.robot").write_text(
        "*** Keywords ***\nLogin\n    Log    A\nOther\n    Log    B\n"
        "*** Test Cases ***\nOrder\n    Other\n", encoding="utf-8",
    )
    assert api.post("/index/local", json={"root": str(tmp_path)}).status_code == 200
    monkeypatch.setenv("RF_RAG_SEARCH_TOP_K", "1")
    params = {"q": "Login"}
    data = api.get("/search", params=params).json()
    assert data["limit"] == 1 and len(data["results"]) == 1
    data = api.get("/search", params={**params, "limit": 3}).json()
    assert data["limit"] == 3 and len(data["results"]) == 3

    monkeypatch.setenv("RF_RAG_SEARCH_MAX_DISTANCE", "0")
    data = api.get("/search", params={**params, "limit": 3}).json()
    assert [hit["metadata"]["name"] for hit in data["results"]] == ["Login"]
    data = api.get("/search", params={**params, "doc_type": "testcase"}).json()
    assert data["status"] == "ready" and data["results"] == []


def test_exact_keyword_wins_outside_semantic_top_one(api, chroma, monkeypatch, tmp_path):
    class MisleadingVectors(Embedder):
        def embed(self, texts):
            # The exact keyword deliberately has a worse semantic distance than KW1.
            return [[0.0, 1.0] if "Keyword: KW2" in text else [1.0, 0.0] for text in texts]

    monkeypatch.setattr(search, "create_embedder", lambda settings: MisleadingVectors())
    (tmp_path / "suite.robot").write_text(
        "*** Keywords ***\nKW1\n    Log    A\nKW2\n    Log    B\n"
        "*** Test Cases ***\nKW2\n    KW1\n", encoding="utf-8",
    )
    assert api.post("/index/local", json={"root": str(tmp_path)}).status_code == 200
    params = {"q": "KW2", "doc_type": "keyword", "limit": 1}
    response = api.get("/search", params=params)
    assert response.status_code == 200
    [hit] = response.json()["results"]
    assert hit["metadata"]["name"] == "KW2"
    assert hit["score"] == 2.0
    assert set(hit) == {"id", "content", "score", "metadata"}
    assert "_keyword_key" not in hit["metadata"]
    assert api.get("/search", params={"q": "KW2", "limit": 1}).json()["results"][0]["id"] == hit["id"]
    monkeypatch.setenv("RF_RAG_SEARCH_MAX_DISTANCE", "2")
    assert api.get("/search", params=params).json()["results"] == [hit]
    monkeypatch.setenv("RF_RAG_SEARCH_MAX_DISTANCE", "0")
    filtered = api.get("/search", params=params).json()
    assert filtered["filters"] == {"type": "keyword", "max_distance": 0.0}
    assert [r["metadata"]["name"] for r in filtered["results"]] == ["KW1"]
    monkeypatch.delenv("RF_RAG_SEARCH_MAX_DISTANCE")

    params["doc_type"] = "testcase"
    [case] = api.get("/search", params=params).json()["results"]
    assert case["metadata"]["type"] == "testcase"


def test_exact_name_normalization_and_semantic_fill_without_duplicates(
    api, chroma, monkeypatch, tmp_path
):
    monkeypatch.setattr(search, "create_embedder", lambda settings: FixedVectors())
    (tmp_path / "suite.robot").write_text(
        "*** Keywords ***\nOpen Session\n    Log    A\nLogin\n    Log    B\n",
        encoding="utf-8",
    )
    (tmp_path / "resource.resource").write_text(
        "*** Keywords ***\nopen_session\n    Log    C\n", encoding="utf-8",
    )
    assert api.post("/index/local", json={"root": str(tmp_path)}).status_code == 200
    response = api.get("/search", params={"q": "OPEN_session", "doc_type": "keyword", "limit": 3})
    hits = response.json()["results"]
    assert {h["metadata"]["name"] for h in hits[:2]} == {"Open Session", "open_session"}
    assert hits[2]["metadata"]["name"] == "Login"
    assert len({h["id"] for h in hits}) == 3


@pytest.mark.skipif(not os.getenv("RF_RAG_TEST_MODEL"), reason="Local MiniLM not supplied")
def test_real_model_keeps_exact_and_semantic_search_distinct(api, chroma, monkeypatch):
    monkeypatch.setenv("RF_RAG_EMBEDDINGS_MODEL", os.environ["RF_RAG_TEST_MODEL"])
    workspace = Path(__file__).resolve().parents[1] / "functionnal" / "data" / "index_local" / "workspace"
    assert api.post("/index/local", json={"root": str(workspace)}).status_code == 200
    for query, expected in [("KW2", "KW2"), ("Keyword from resource", "KW1")]:
        response = api.get("/search", params={"q": query, "doc_type": "keyword", "limit": 1})
        assert response.status_code == 200
        assert [hit["metadata"]["name"] for hit in response.json()["results"]] == [expected]


def test_text_and_vector_search_share_document_identity(api, chroma, tmp_path, monkeypatch):
    monkeypatch.setattr(search, "create_embedder", lambda settings: FixedVectors())
    (tmp_path / "suite.robot").write_text(
        "*** Keywords ***\nLogin\n    Log    Hello\n*** Test Cases ***\nOrder\n    Login\n",
        encoding="utf-8",
    )
    assert api.post("/index/local", json={"root": str(tmp_path)}).status_code == 200
    for doc_type, query in [("keyword", "Login"), ("testcase", "Order")]:
        params = {"q": query, "doc_type": doc_type}
        [semantic] = api.get("/search", params=params).json()["results"]
        [text] = api.get(
            "/search", params={**params, "root": str(tmp_path), "mode": "text"}
        ).json()["results"]
        assert {k: semantic[k] for k in ("id", "metadata", "content")} == {
            k: text[k] for k in ("id", "metadata", "content")
        }
        assert "score" in semantic and "score" not in text
