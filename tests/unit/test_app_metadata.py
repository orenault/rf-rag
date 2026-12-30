from pathlib import Path
import tomllib

from click.testing import CliRunner

from rf_rag import __version__
from rf_rag.api.server import app
from rf_rag.cli.main import cli
from rf_rag.config.settings import settings


def test_app_title():
    assert app.title == settings.app_name
    assert app.title == "rf-rag"


def test_app_version():
    assert app.version == settings.version
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    package = next(item for item in lock["package"] if item["name"] == "rf-rag")
    assert app.version == __version__ == project["project"]["version"] == package["version"]


def test_cli_version_and_banner_match_api():
    runner = CliRunner()
    version = runner.invoke(cli, ["--version"])
    assert version.exit_code == 0
    assert version.output.strip() == f"rf-rag, version {app.version}"
    ping = runner.invoke(cli, ["ping"])
    assert ping.exit_code == 0
    assert f"RF-RAG — v{app.version}" in ping.output
    config = runner.invoke(cli, ["config"])
    assert config.exit_code == 0 and f"{settings.api_host}:{settings.api_port}" in config.output
