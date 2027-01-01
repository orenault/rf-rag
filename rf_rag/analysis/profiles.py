"""Portable profiles are hints, not installation scripts or proof of a version."""
from functools import lru_cache
from importlib.resources import files
import json
from pathlib import Path
import re
import tomllib

from .catalog import Catalog

RF_REFERENCE = "7.5.1"
STANDARD = ("BuiltIn", "Collections", "String", "OperatingSystem", "DateTime", "Process",
            "XML", "Dialogs", "Screenshot", "Telnet", "Easter", "Remote")

def _directory():
    """Shipped import hints. Never derive a distribution name from a repository slug."""
    data = json.loads(files("rf_rag").joinpath("data", "libraries.json").read_text(encoding="utf-8"))
    profiles = {"standard": list(STANDARD)}
    packages = {name: "robotframework" for name in STANDARD}
    repos = {}
    seen = {n.casefold() for n in STANDARD}
    for item in data:
        name, package, group = item["name"], item["package"], item["group"]
        if (name.casefold() in seen or group == "standard"
                or not re.fullmatch(r"[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*", name, re.ASCII)
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", package)
                or not re.fullmatch(r"[a-z0-9_-]+", group)):
            raise ValueError(f"Invalid or duplicate library: {name}")
        seen.add(name.casefold())
        profiles.setdefault(group, []).append(name)
        packages[name] = package
        if item.get("repository"):
            repos[name] = item["repository"]
    return {key: tuple(names) for key, names in profiles.items()}, packages, repos


PROFILES, PACKAGES, REPOSITORIES = _directory()
NAMES = {n.casefold(): n for n in PACKAGES}
MANIFESTS = {"pyproject.toml", "requirements.txt", "uv.lock", "poetry.lock", "Pipfile.lock",
             "requirements.lock", "constraints.txt", "robot.toml"}


def canonical(name):
    if name.casefold().startswith("robot.libraries."):
        core = name.split(".")[-1]
        if core in STANDARD:
            return core
    return NAMES.get(name.casefold(), name)


@lru_cache(maxsize=1)
def reference():
    file = files("rf_rag").joinpath("data", "reference", f"robotframework-{RF_REFERENCE}.json")
    return tuple(Catalog.model_validate(row) for row in json.loads(file.read_text(encoding="utf-8")))


def profile_list():
    counts = {lib.name: len(lib.keywords) for lib in reference()}
    return {key: [dict(name=name, package=PACKAGES[name], repository=REPOSITORIES.get(name),
                       reference=RF_REFERENCE if name in counts else None,
                       keywords=counts.get(name, 0)) for name in group] for key, group in PROFILES.items()}


def _package(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def pins(root: Path):
    """Use exact versions only. A range or multiple locked versions is not a pin."""
    found = {}
    def add(name, value):
        if isinstance(name, str) and isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.!+_-]*", value):
            found.setdefault(_package(name), set()).add(value)

    for name in sorted(MANIFESTS):
        path = root / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 8 * 1024 * 1024:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
            if name in {"uv.lock", "poetry.lock"}:
                for row in tomllib.loads(text).get("package", []):
                    if isinstance(row, dict):
                        add(row.get("name"), row.get("version"))
            elif name == "Pipfile.lock":
                for section in ("default", "develop"):
                    for key, value in json.loads(text).get(section, {}).items():
                        version = value.get("version", "")
                        if version.startswith("=="):
                            add(key, version[2:])
            elif name == "pyproject.toml":
                cfg = tomllib.loads(text)
                requirements = cfg.get("project", {}).get("dependencies", [])
                for group in cfg.get("dependency-groups", {}).values():
                    requirements += [v for v in group if isinstance(v, str)]
                for key, version in cfg.get("tool", {}).get("poetry", {}).get("dependencies", {}).items():
                    if isinstance(version, str):
                        add(key, version.removeprefix("=="))
                text = "\n".join(requirements)
            elif name == "robot.toml":
                continue
            for line in text.splitlines():
                match = re.match(r"^\s*([\w.-]+)(?:\[[^]]+\])?\s*==\s*([\w.+!-]+)\s*(?:#.*)?$", line)
                if match:
                    add(*match.groups())
        except (ValueError, TypeError, AttributeError, OSError):
            continue
    return {name: sorted(values) for name, values in found.items()}


def requirements(meta):
    """Walk both suites and resources, including aliases and static Import Library calls."""
    from .graph import _path, _library
    from rf_rag.parser.keyword_body import Import

    rows = {}
    def record(owner, imp):
        name = canonical(imp.name)
        alias, lang = _library(imp)
        local = _path(owner, name, meta.root) if name.lower().endswith(".py") else None
        if not local and name.isidentifier():
            local = _path(owner, name + ".py", meta.root)
        if local and any(lib.path == local for lib in meta.python_libraries):
            kind = "local"
        elif any(x in name for x in ("${", "@{", "&{", "%{")):
            kind = "dynamic"
        elif name == "Remote":
            kind = "remote"
        else:
            kind = "library"
        item = rows.setdefault(name.casefold(), dict(name=name, package=PACKAGES.get(name),
                                                     kind=kind, sites=[]))
        item["sites"].append(dict(source=owner.relative_to(meta.root).as_posix(), line=imp.line,
                                  alias=alias, language=lang))
    for file in (*meta.robot_suites, *meta.resource_files):
        for imp in file.imports:
            if imp.kind == "library":
                record(file.path, imp)
    for entry in (*meta.keywords, *meta.tests):
        for call in entry.steps:
            if call.name.casefold().replace("_", "").replace(" ", "") in {"importlibrary", "builtin.importlibrary"}:
                if call.args:
                    record(entry.source, Import("library", call.args[0], call.line, call.args[1:]))
    if meta.robot_suites or meta.resource_files:
        rows.setdefault("builtin", dict(name="BuiltIn", package="robotframework", kind="library", sites=[]))
    return list(rows.values())
