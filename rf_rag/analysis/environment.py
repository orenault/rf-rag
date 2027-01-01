"""Distribution evidence from an explicitly selected environment. Never import its code."""
from dataclasses import dataclass
from importlib.metadata import PathDistribution
from pathlib import Path
import re

from .profiles import PACKAGES, STANDARD, _package, canonical


@dataclass(frozen=True)
class Environment:
    distributions: dict[str, str] | None = None
    complete: bool = False
    label: str = ""
    site: Path | None = None

    def version(self, package):
        if not package or self.distributions is None:
            return None
        return self.distributions.get(_package(package))


def inspect_target(python: Path | None) -> Environment:
    """Read only the selected venv's dist-info. Do not start Python, process .pth or use sys.path."""
    if not python:
        return Environment()
    exe = python.expanduser().absolute()  # A venv executable is often a symlink.
    root = exe.parent.parent
    if not exe.is_file() or exe.parent.name.lower() not in ("bin", "scripts"):
        return Environment()
    try:
        cfg = (root / "pyvenv.cfg").read_text(encoding="utf-8-sig")
        sites = [p for p in (root / "Lib/site-packages", *(root / "lib").glob("python*/site-packages"))
                 if p.is_dir()]
        if len({s.resolve() for s in sites}) != 1:
            return Environment()
        complete = bool(re.search(r"(?im)^include-system-site-packages\s*=\s*false\s*$", cfg))
        found = {}
        for path in sites[0].glob("*.dist-info"):
            item = PathDistribution(path)
            name, version = item.metadata.get("Name"), item.version
            if not name or not version or _package(name) in found:
                return Environment()
            found[_package(name)] = version
        return Environment(found, complete, root.name, sites[0])
    except (OSError, ValueError, UnicodeError):
        return Environment()


def availability(target, name, version, row=None, package=None, declared=()):
    """Keep package presence, project imports and version compatibility independent."""
    name = canonical(name)
    package = package or PACKAGES.get(name) or (row or {}).get("package")
    imported = bool((row or {}).get("sites")) or name == "BuiltIn"
    declared = list(declared or (row or {}).get("declared", ()))
    installed = target.version(package)
    state = "unknown"
    if installed:
        state = "installed" if not version or version == installed else "different_version"
    elif package and target.complete:
        state = "not_installed"
    if state == "installed":
        action = "reuse" if imported else "add_import"
    elif state == "different_version":
        action = "change_version"
    elif state == "not_installed":
        action = "install_declared" if imported or declared or name in STANDARD else "add_dependency"
    else:
        action = "verify_environment"
    return dict(package=package, installed_version=installed, installation=state,
                project_imported=imported, declared_versions=declared, target=target.label or None,
                new_dependency=None if state == "unknown" else action == "add_dependency",
                dependency_action=action)


def annotate(graph, target):
    """Attach evidence at read time. Never persist it in a snapshot or vector index."""
    graph.target = target
    rows = {r["name"].casefold(): r for r in graph.dependencies if r["kind"] == "library"}
    for row in rows.values():
        row["availability"] = availability(target, row["name"], row.get("version"), row)
    graph.availability = {}
    for lib in graph.catalog_versions:
        name = lib.name.casefold()
        package = PACKAGES.get(lib.name) or lib.package
        declared = graph.locked.get(_package(package), ()) if package else ()
        info = availability(target, lib.name, lib.version, rows.get(name), package, declared)
        graph.availability[name, lib.version] = info
    for node in (*graph.nodes.values(), *graph.archived.values()):
        if node["kind"] == "library":
            name = node["parent"].casefold()
            node["active"] = graph.versions.get(name, node["version"]) == node["version"]
            node["availability"] = graph.availability[name, node["version"]]
    return graph
