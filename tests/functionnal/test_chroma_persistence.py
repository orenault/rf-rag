"""Verify the disk index across independent Python processes without downloading a model."""
import os
from pathlib import Path
import subprocess
import sys


def test_chroma_path_across_restarts(tmp_path):
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "suite.robot").write_text("*** Keywords ***\nLogin\n    Log    hello\n", encoding="utf-8")
    (tmp_path / "rf-rag.toml").write_text(
        '[search]\nenabled = true\n[chroma]\npath = "db"\n', encoding="utf-8"
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith("RF_RAG_")}
    env.update(PYTHONPATH=str(root), PYTHONWARNINGS="error")
    script = """
from fastapi.testclient import TestClient
from rf_rag.api.server import create_app
from rf_rag.rag import search


class FixedEmbedder:
    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


search.create_embedder = lambda settings: FixedEmbedder()
with TestClient(create_app()) as api:
    if action == "index":
        assert api.post("/index/local", json={"root": "."}).status_code == 200
    assert api.get("/stats?index=true").json()["index"]["documents"] == 1
    response = api.get("/search", params={"q": "Login"})
    if action == "new_model":
        assert response.status_code == 503
    else:
        assert response.json()["results"][0]["metadata"]["name"] == "Login"
"""
    for action in ("index", "restart", "new_model"):
        if action == "new_model":
            env["RF_RAG_EMBEDDINGS_MODEL"] = str(tmp_path / "another-model")
        result = subprocess.run(
            [sys.executable, "-c", f"action = {action!r}\n" + script],
            cwd=tmp_path, env=env, capture_output=True, timeout=30,
        )
        assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert (tmp_path / "db" / "chroma.sqlite3").is_file()
