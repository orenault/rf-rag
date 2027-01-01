"""RF-RAG package."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import tomllib

__all__ = ["__version__", "open_workspace", "import_library", "open_knowledge", "import_guide"]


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


def import_library(name, version, *, root=".", package="", config=None, trusted=False, rf_version=None, libraries=None):
    """Add keywords to a workspace. trusted=True permits running the selected package's code."""
    from rf_rag.analysis.acquisition import import_library as acquire

    return acquire(name, version, root=root, package=package, config=config, trusted=trusted, rf_version=rf_version,
                   libraries=libraries)


def open_knowledge(root=".", *, config=None):
    """Search the current workspace, registered projects, saved catalogs and explicit guides."""
    from rf_rag.analysis.explorer import Explorer
    from rf_rag.analysis.guides import read_guides
    from rf_rag.analysis.knowledge import Knowledge
    from rf_rag.analysis.project_store import saved_projects
    from rf_rag.analysis.workspace import workspace
    from rf_rag.config.settings import Settings

    config = config or Settings()
    base = workspace(root, config)
    others = saved_projects(config.catalog_dir, config.library_versions, base.target)
    graph = Knowledge([("base", str(base.root), base), *others])
    graph.guides = read_guides(config.catalog_dir)
    return Explorer(graph)


def import_guide(path, *, source="", rf_version="", config=None):
    """Explicit local import. The source URL is provenance only, never downloaded."""
    from rf_rag.analysis.guides import Guide, MAX_BYTES, save_guide
    from rf_rag.config.settings import Settings

    path = Path(path)
    if path.is_symlink() or path.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a local Markdown file up to 512 KiB.")
    guide = Guide(name=path.name, source=source, rf_version=rf_version,
                  text=path.read_text(encoding="utf-8-sig"))
    return save_guide((config or Settings()).catalog_dir, guide)
