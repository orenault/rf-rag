"""RF-RAG package."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import tomllib

__all__ = ["__version__"]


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
