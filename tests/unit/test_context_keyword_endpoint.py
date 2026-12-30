from fastapi.testclient import TestClient
from rf_rag.api.server import create_app

def test_context_keyword_endpoint():
    app = create_app()
    client = TestClient(app)
    resp = client.get('/context/keyword', params={'name': 'Log'})
    assert resp.status_code == 200


def test_context_uses_requested_workspace_and_direct_calls_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    (tmp_path / "other.robot").write_text(
        "*** Keywords ***\nLogin\n    Unrelated\n", encoding="utf-8",
    )
    (project / "suite.robot").write_text(
        "*** Keywords ***\nLogin\n    Open Session\n    Open Session\n",
        encoding="utf-8",
    )
    (project / "auth.resource").write_text(
        "*** Keywords ***\nOpen Session\n    BuiltIn.Log    hello\n",
        encoding="utf-8",
    )
    with TestClient(create_app()) as client:
        response = client.get("/context/keyword", params={"root": str(project), "name": "Login"})
        assert response.status_code == 200
        assert response.json() == {"keyword": "Login", "calls": ["Open Session"]}
        response = client.get("/context/keyword", params={"root": str(project), "name": "open_session"})
        assert response.json() == {"keyword": "open_session", "calls": ["BuiltIn.Log"]}


def test_context_defaults_to_current_directory_and_preserves_empty_result(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "suite.robot").write_text(
        "*** Keywords ***\nLogin\n    Log    hello\n", encoding="utf-8",
    )
    with TestClient(create_app()) as client:
        assert client.get("/context/keyword", params={"name": "Login"}).json() == {
            "keyword": "Login", "calls": ["Log"],
        }
        assert client.get("/context/keyword", params={"name": "Unknown"}).json() == {
            "keyword": "Unknown", "calls": [],
        }


def test_context_rejects_missing_workspace_and_invalid_name(tmp_path):
    with TestClient(create_app()) as client:
        params = {"root": str(tmp_path / "missing"), "name": "Login"}
        assert client.get("/context/keyword", params=params).status_code == 400
        assert client.get("/context/keyword").status_code == 422
        assert client.get("/context/keyword", params={"name": "   "}).status_code == 422
