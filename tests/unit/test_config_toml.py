import os
from pathlib import Path
import subprocess
import sys
import tomllib

import pytest

from rf_rag.config.settings import Settings


@pytest.fixture
def config(monkeypatch, tmp_path):
    for key in list(os.environ):
        if key.startswith("RF_RAG_"):
            monkeypatch.delenv(key)
    monkeypatch.chdir(tmp_path)
    return tmp_path / "rf-rag.toml"


def test_defaults_preserve_offline_behavior(config):
    settings = Settings()
    assert settings.api_port == 8000 and settings.api_host == "127.0.0.1"
    assert settings.language == "en" and settings.chroma_persist_dir is None
    assert settings.SEARCH_ENABLED is False and settings.llm_provider == "disabled"
    assert not config.exists()


def test_project_toml_and_priority(config, monkeypatch):
    config.write_text("""
[api]
port = 8100
host = "localhost"
[cli]
language = "fr"
[robot]
languages = ["Japanese", "pt-BR"]
[chroma]
path = "./data/chroma"
[search]
enabled = true
top_k = 8
max_distance = 1.2
[embeddings]
provider = "onnx"
model = "models/onnx"
[index]
url_cache = "sources"
[llm]
provider = "local"
model = "demo"
endpoint = "http://127.0.0.1:11434"
""", encoding="utf-8")
    settings = Settings()
    assert settings.api_port == 8100 and settings.api_host == "localhost"
    assert settings.language == "fr"
    assert settings.robot_languages == ("ja", "pt-BR", "en")
    assert settings.SEARCH_ENABLED and settings.search_top_k == 8
    assert settings.search_max_distance == 1.2
    assert settings.chroma_persist_dir == config.parent / "data/chroma"
    assert settings.embeddings_model == config.parent / "models/onnx"
    assert settings.url_cache_dir == config.parent / "sources"
    assert settings.llm_provider == "local" and settings.llm_model == "demo"
    assert settings.llm_endpoint.port == 11434
    monkeypatch.setenv("RF_RAG_API_PORT", "8200")
    monkeypatch.setenv("RF_RAG_SEARCH_ENABLED", "false")
    assert Settings().api_port == 8200 and not Settings().SEARCH_ENABLED
    assert Settings(api_port=8300).api_port == 8300


def test_explicit_config_file_is_relative_to_its_own_directory(config, monkeypatch):
    config.write_text("[api]\nport = 8001", encoding="utf-8")
    custom = config.parent / "cfg" / "custom.toml"
    custom.parent.mkdir()
    custom.write_text('[chroma]\npath = "db"', encoding="utf-8")
    monkeypatch.setenv("RF_RAG_CONFIG", str(custom))
    assert Settings().chroma_persist_dir == custom.parent / "db"
    assert Settings().api_port == 8000
    custom.unlink()
    with pytest.raises(ValueError, match="custom.toml"):
        Settings()



@pytest.mark.parametrize("data", [
    "[api]\nport = 65536", "[search]\ntop_k = 0", '[cli]\nlanguage="  "',
    '[robot]\nlanguages=["not_a_language.py"]',
    "[unknown]\nx=1", "[api]\nportt=8000", "[cli", '[chroma]\npath=""',
    '[llm]\nendpoint="https://user:secret@example.com/"', '[llm]\nprovider="unknown"',
    '[api]\nhost=" "',
])
def test_bad_configuration_is_not_silently_ignored(config, data):
    config.write_text(data, encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        Settings()
    assert "secret" not in str(exc.value)


def test_cli_reports_a_bad_toml_without_a_traceback(config):
    config.write_text("[api]\nportt = 123", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2]))
    run = subprocess.run([sys.executable, "-m", "rf_rag.cli.main", "config"],
                         capture_output=True, env=env, timeout=15)
    assert run.returncode != 0
    assert b"api.portt" in run.stderr and b"Traceback" not in run.stderr


def test_example_and_lock_are_consistent(config):
    root = Path(__file__).resolve().parents[2]
    config.write_bytes((root / "rf-rag.example.toml").read_bytes())
    assert Settings().api_port == 8000
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    package = next(p for p in lock["package"] if p["name"] == "rf-rag")
    direct = {p["name"] + p.get("specifier", "") for p in package["metadata"]["requires-dist"]}
    assert direct == set(project["project"]["dependencies"])
