from io import BytesIO
import json
from pathlib import Path
import socket
from unittest.mock import MagicMock, Mock
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from fastapi.testclient import TestClient
import pytest

from rf_rag.api.server import create_app
from rf_rag.index import url_source, url_workspace


URL = "https://example.org/tests.zip"
SUITE = "*** Keywords ***\nLogin\n    Log    hello\n*** Test Cases ***\nVerify Login\n    Login\n"


def archive(files):
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as bundle:
        for path, content in files.items():
            bundle.writestr(path, content)
    return stream.getvalue()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("RF_RAG_URL_CACHE_DIR", str(tmp_path / "sources"))
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    with TestClient(create_app()) as api:
        yield api


@pytest.mark.parametrize("body", [
    {}, {"url": 42}, {"url": ""}, {"url": "file:///test.robot"},
    {"url": "http://example.org/a.robot"}, {"url": "https://example.org/a.html"},
    {"url": "https://example.org:8080/a.robot"}, {"url": "https://localhost/a.robot"},
    {"url": "https://127.0.0.1/a.py"}, {"url": "https://[::1]/a.zip"},
    {"url": "https://169.254.169.254/a.robot"}, {"url": "https://10.2.3.4/a.robot"},
    {"url": "https://user:pass@example.org/a.robot"},
    {"url": "https://example.org/a.robot?token=value"}, {"url": "https://example.org/a.robot#x"},
    {"url": URL, "root": "override"},
])
def test_bad_request_never_downloads(client, monkeypatch, body):
    fetch = Mock()
    monkeypatch.setattr(url_workspace, "download", fetch)
    assert client.post("/index/url", json=body).status_code == 422
    fetch.assert_not_called()


def test_url_import_uses_local_index_and_text_search_without_a_model(client, monkeypatch, tmp_path):
    payload = archive({
        "team/test.robot": SUITE, "team/common.resource": "*** Keywords ***\nExit\n    Log    OK",
        "team/library.py": "raise AssertionError('Do not execute')\n@library\nclass Lib:\n    def my_kw(self): pass",
        "README.md": "ignore", ".git/no.robot": SUITE,
    })
    monkeypatch.setattr(url_workspace, "download", lambda url: payload)
    response = client.post("/index/url", json={"url": URL})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["url"] == URL
    root = Path(data["root"])
    assert root.parent == tmp_path / "sources"
    assert not (root / "README.md").exists()
    assert data["keywords_indexed"] == 3 and data["testcases_indexed"] == 1
    assert {kw["name"] for kw in data["keywords"]} == {"Login", "my_kw", "Exit"}
    assert client.post("/index/local", json={"root": str(root)}).json() == {
        k: v for k, v in data.items() if k != "url"
    }
    text = client.get("/search", params={"q": "Login", "mode": "text", "root": str(root)})
    assert text.json()["results"][0]["metadata"]["name"] == "Login"
    assert client.get("/context/keyword", params={"name": "Login", "root": root}).json()["calls"] == ["Log"]



def test_reindex_preserves_root_and_rolls_back_bad_refresh(client, monkeypatch):
    url = "https://example.org/My%20Tests.robot"
    fetch = Mock(side_effect=[SUITE.encode(), b"no keywords", SUITE.replace("Login", "Logout").encode()])
    monkeypatch.setattr(url_workspace, "download", fetch)
    first = client.post("/index/url", json={"url": url}).json()
    path = Path(first["root"]) / "My Tests.robot"
    assert path.read_text(encoding="utf-8") == SUITE
    assert client.post("/index/url", json={"url": url}).status_code == 422
    assert path.read_text(encoding="utf-8") == SUITE
    new = client.post("/index/url", json={"url": url}).json()
    assert first["root"] == new["root"]
    assert new["keywords"][0]["name"] == "Logout"


@pytest.mark.parametrize("filename", [
    "../escape.robot", "/abs.robot", "C:/bad.robot", "sub/../../bad.robot",
    r"sub\bad.robot", "a:stream.robot", "CON.py", "foo/. /file.robot",
])
def test_bad_archive_paths_do_not_escape_or_leave_partial_workspace(client, monkeypatch, tmp_path, filename):
    # Preserve the raw entry name: zipfile normalizes backslashes on Windows.
    entry = ZipInfo(filename)
    entry.filename = filename
    payload = archive({"ok.robot": SUITE, entry: SUITE})
    monkeypatch.setattr(url_workspace, "download", lambda url: payload)
    assert client.post("/index/url", json={"url": URL}).status_code == 422
    assert not list(tmp_path.rglob("*.robot"))


def test_bad_zip_and_limits(client, monkeypatch):
    link = ZipInfo("link.robot")
    link.external_attr = 0o120777 << 16
    for data in [b"not a zip", archive({"README.md": "empty"}), archive({link: "target"}),
                 archive({"A.robot": SUITE, "a.robot": SUITE})]:
        monkeypatch.setattr(url_workspace, "download", lambda url: data)
        assert client.post("/index/url", json={"url": URL}).status_code == 422
    monkeypatch.setattr(url_workspace, "MAX_EXPANDED", 1)
    monkeypatch.setattr(url_workspace, "download", lambda url: archive({"A.robot": SUITE}))
    assert client.post("/index/url", json={"url": URL}).status_code == 422


def test_progress_is_opt_in_and_counts_files(client, monkeypatch):
    monkeypatch.setattr(url_workspace, "download", lambda url: archive({"a.robot": SUITE, "b.robot": SUITE}))
    resp = client.post("/index/url?progress=true", json={"url": URL})
    assert resp.headers["content-type"] == "application/x-ndjson"
    events = [json.loads(line) for line in resp.text.splitlines()]
    assert [e["phase"] for e in events[:-1]] == ["download", "scan", "files", "files", "files"]
    assert [e["current"] for e in events[2:-1]] == [0, 1, 2]
    assert all(e["total"] == 2 for e in events[2:-1])
    assert events[-1]["result"]["keywords_indexed"] == 2
    assert events[-1]["result"] == client.post("/index/url", json={"url": URL}).json()



def test_private_dns_and_redirects_do_not_connect_to_internal_hosts(client, monkeypatch):
    address = Mock(return_value=[(socket.AF_INET, 1, 6, "", ("127.0.0.1", 443))])
    connect = Mock()
    monkeypatch.setattr(socket, "getaddrinfo", address)
    monkeypatch.setattr(socket, "create_connection", connect)
    assert client.post("/index/url", json={"url": URL}).status_code == 422
    connect.assert_not_called()
    remote = Mock()
    response = remote.getresponse.return_value
    response.status = 302
    response.getheader.return_value = "https://127.0.0.1/a.robot"
    connect = Mock(return_value=remote)
    monkeypatch.setattr(url_source, "_connect", connect)
    assert client.post("/index/url", json={"url": URL}).status_code == 422
    connect.assert_called_once_with("example.org")
    remote.close.assert_called_once()


def test_download_bounded_and_errors_reach_both_clients(client, monkeypatch):
    remote = Mock()
    response = remote.getresponse.return_value
    response.status = 200
    response.getheader.side_effect = lambda name, default=None: default
    response.read.side_effect = [b"1234", b"5678"]
    monkeypatch.setattr(url_source, "_connect", lambda host: remote)
    monkeypatch.setattr(url_source, "MAX_DOWNLOAD", 6)
    assert client.post("/index/url", json={"url": URL}).status_code == 422
    response.status = 404
    assert client.post("/index/url", json={"url": URL}).status_code == 502
    events = client.post("/index/url?progress=true", json={"url": URL}).text.splitlines()
    assert json.loads(events[-1])["status"] == 502
    assert remote.close.call_count == 3


def test_https_request_uses_only_the_requested_path(monkeypatch):
    remote = Mock()
    response = remote.getresponse.return_value
    response.status = 200
    response.getheader.side_effect = lambda name, default=None: default
    response.read.side_effect = [SUITE.encode(), b""]
    monkeypatch.setattr(url_source, "_connect", lambda host: remote)
    assert url_source.download("https://example.org/a.robot") == SUITE.encode()
    assert remote.request.call_args.args == ("GET", "/a.robot")
    remote.close.assert_called_once()



def test_pinned_public_ip_and_verified_tls(monkeypatch):
    resolver = Mock(return_value=[(socket.AF_INET, 1, 6, "", ("93.184.216.34", 443))])
    connect = MagicMock()
    context = Mock()
    monkeypatch.setattr(socket, "getaddrinfo", resolver)
    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(url_source.ssl, "create_default_context", lambda: context)
    conn = url_source._connect("example.org")
    connect.assert_called_once_with(("93.184.216.34", 443), timeout=15)
    context.wrap_socket.assert_called_once_with(
        connect.return_value.__enter__.return_value, server_hostname="example.org"
    )
    conn.close()


def test_reindex_url_preserves_vectors_of_other_workspaces(client, monkeypatch, tmp_path):
    from chromadb import EphemeralClient
    from chromadb.config import Settings as ChromaSettings

    from rf_rag.rag import search

    chroma = EphemeralClient(settings=ChromaSettings(anonymized_telemetry=False))
    monkeypatch.setattr(search, "get_chroma_client", lambda: chroma)
    monkeypatch.setattr(search, "COLLECTION_NAME", "test-url-index")
    monkeypatch.setattr(search, "create_embedder", lambda settings: Mock(
        embed=lambda texts: [[1.0, 0.0] for _ in texts]
    ))
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "true")
    payloads = [archive({"a.robot": SUITE}), archive({"b.robot": SUITE.replace("Login", "Logout")})]
    monkeypatch.setattr(url_workspace, "download", lambda url: payloads.pop(0))
    other = tmp_path / "other"
    other.mkdir()
    (other / "other.robot").write_text("*** Keywords ***\nKeep\n    Log    keep", encoding="utf-8")
    try:
        assert client.post("/index/local", json={"root": str(other)}).status_code == 200
        for expected in ("Login", "Logout"):
            response = client.post("/index/url", json={"url": URL})
            assert response.status_code == 200, response.text
            result = client.get("/search", params={"q": expected, "doc_type": "keyword"}).json()
            assert result["results"][0]["metadata"]["name"] == expected
            assert {hit["metadata"]["name"] for hit in result["results"]} == {expected, "Keep"}
            assert client.get("/stats?index=true").json()["index"] == {"enabled": True, "documents": 3}
    finally:
        if search.COLLECTION_NAME in [c.name for c in chroma.list_collections()]:
            chroma.delete_collection(search.COLLECTION_NAME)
