"""RF-RAG package."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import tomllib

__all__ = ["__version__", "open_workspace"]


def _project_version() -> str:
    # A source checkout may be newer than its editable installation.
    path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if path.is_file():
        project = tomllib.loads(path.read_text(encoding="utf-8")).get("project", {})
        if project.get("name") == "rf-rag" and "version" in project:
            return project["version"]
    try:
        return version("rf-rag")
    except PackageNotFoundError:
        return "0+unknown"


__version__ = _project_version()


def open_workspace(root=".", *, config=None, demo=False, versions=None, plugins=False):
    """Open a local RF workspace without starting a server."""
    from rf_rag.analysis.explorer import Explorer
    from rf_rag.analysis.workspace import workspace
    from rf_rag.config.settings import Settings

    return Explorer(workspace(root, config or Settings(), demo=demo, versions=versions, plugins=plugins))
