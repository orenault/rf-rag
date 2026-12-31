"""Explicit imports, isolated from the selected project and the general indexing API."""
import base64
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
import re
from secrets import token_hex
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal
from urllib.parse import quote, unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field

from rf_rag.analysis.catalog import Bundle, Catalog, from_json, save
from rf_rag.analysis.explorer import Explorer
from rf_rag.analysis.features import scenarios
from rf_rag.analysis.graph import Graph, analyze
from rf_rag.analysis.insights import statistics
from rf_rag.fs.file_walker import DEFAULT_EXCLUDES
from rf_rag.index.url_source import MAX_DOWNLOAD, RF_SUFFIXES, download, validate_url
from rf_rag.index.url_workspace import MAX_FILES, _safe_path, _write_archive

PROJECT = RF_SUFFIXES | {".feature"}
MAX_PROJECTS = 8


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class File(Input):
    name: str = Field(min_length=1, max_length=512)
    data: str = Field(min_length=1)


class TranslationFile(Input):
    language: str = Field(min_length=2, max_length=24)
    version: str = Field(min_length=1, max_length=80)
    file: File


class Source(Input):
    kind: Literal["project", "catalog"]
    source: Literal["local", "url", "github", "gitlab"]
    url: str = Field(default="", max_length=2048)
    ref: str = Field(default="", max_length=160)
    file_path: str = Field(default="", max_length=512)
    ref_type: Literal["branch", "tag", "commit"] = "branch"
    files: list[File] = Field(default_factory=list, max_length=MAX_FILES)
    version: str = Field(default="", max_length=80)
    translations: list[TranslationFile] = Field(default_factory=list, max_length=12)


class Confirm(Input):
    token: str = Field(pattern=r"^[a-f0-9]{32}$")
    persist: bool = False


def repository_url(source: Source):
    """Only public repository roots, never a clone, a credential or a shell command."""
    parsed = urlsplit(validate_url(source.url, require_suffix=False))
    host = {"github": "github.com", "gitlab": "gitlab.com"}[source.source]
    parts = parsed.path.strip("/").split("/")
    if parts[-1].endswith(".git"):
        parts[-1] = parts[-1][:-4]
    if (parsed.hostname != host or len(parts) < 2 or (host == "github.com" and len(parts) != 2)
            or any(not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", p) or p.endswith(".")
                   for p in parts)):
        raise ValueError("Use a public repository root on " + host)
    ref = source.ref
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.\-/]*", ref) or ".." in ref
            or any(not p or p.startswith(".") or p.endswith((".", ".lock")) for p in ref.split("/"))):
        raise ValueError("Specify a branch, tag or commit.")
    if source.ref_type == "commit" and not re.fullmatch(r"[0-9a-fA-F]{40}", ref):
        raise ValueError("Use a full 40-character commit SHA.")
    base = f"https://{host}/" + "/".join(parts)
    if source.kind == "catalog":
        file = _safe_path(source.file_path)
        if file.suffix.lower() != ".json":
            raise ValueError("Specify the path to the Libdoc JSON within the repository.")
        path = quote(str(file))
        if host == "github.com":
            return f"https://raw.githubusercontent.com/{'/'.join(parts)}/{ref}/{path}"
        return f"{base}/-/raw/{ref}/{path}"
    if source.file_path:
        raise ValueError("Project imports use the repository archive.")
    if host == "github.com":
        prefix = {"branch": "refs/heads/", "tag": "refs/tags/", "commit": ""}[source.ref_type]
        return f"{base}/archive/{prefix}{ref}.zip"
    return f"{base}/-/archive/{ref}/{parts[-1]}-{ref.replace('/', '-')}.zip"


def _files(source, directory):
    suffixes = PROJECT | {".zip"} if source.kind == "project" else {".json"}
    if source.source == "local":
        if not source.files or source.url or source.ref or source.file_path:
            raise ValueError("Select local files only.")
        files = [(f.name, base64.b64decode(f.data, validate=True)) for f in source.files]
        label = files[0][0].split("/")[0] if len(files) == 1 or "/" in files[0][0] else "Local"
    else:
        if source.files or not source.url or (source.source == "url" and (source.file_path or source.ref)):
            raise ValueError("Use an HTTPS file or a public project archive.")
        url = source.url if source.source == "url" else repository_url(source)
        name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
        if Path(name).suffix.lower() not in suffixes:
            raise ValueError("Choose a supported file type.")
        data = download(url, extra_suffixes=frozenset({".feature", ".json"}))
        files = [(name, data)]
        label = source.url if source.source == "url" else f"{source.url} · {source.ref}"
        if source.source in {"github", "gitlab"} and source.kind == "project":
            if not data.startswith(b"PK"):
                raise ValueError("Expected a repository ZIP archive.")
    translations = [base64.b64decode(bundle.file.data, validate=True) for bundle in source.translations]
    if sum(len(raw) for _, raw in files) + sum(map(len, translations)) > MAX_DOWNLOAD:
        raise ValueError("Input exceeds 16 MiB.")
    paths = []
    seen = set()
    for name, raw in files:
        path = _safe_path(name)
        suffix = path.suffix.lower()
        if (not raw or suffix not in suffixes or str(path).casefold() in seen
                or DEFAULT_EXCLUDES.intersection(path.parts)):
            raise ValueError("Empty, duplicate, excluded or unsupported source.")
        seen.add(str(path).casefold())
        if suffix == ".zip":
            if len(files) != 1:
                raise ValueError("Choose a single ZIP archive.")
            _write_archive(raw, directory, suffixes=PROJECT)
            paths.extend(p for p in directory.rglob("*") if p.is_file())
        else:
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as fp:
                fp.write(raw)
            paths.append(target)
    return label, paths, translations


def _catalog(source, paths, root, translations):
    if len(paths) != 1:
        raise ValueError("Select one library JSON and add its translations separately.")
    bundles = []
    for i, (tr, raw) in enumerate(zip(source.translations, translations, strict=True)):
        if _safe_path(tr.file.name).suffix.lower() != ".json":
            raise ValueError("Expected a JSON translation.")
        file = root / f"translation-{i}.json"
        file.write_bytes(raw)
        bundles.append(Bundle(tr.language, tr.version, file))
    return from_json(paths[0], source.version or None, tuple(bundles))


@dataclass
class Project:
    label: str
    graph: Graph
    demo: bool

    @cached_property
    def explorer(self):
        return Explorer(self.graph)


@dataclass
class Preview:
    project: str
    candidate: Project
    catalog: Catalog | None


class Projects:
    """One bounded in-memory collection per web server, never a user-supplied server path."""
    def __init__(self, graph, config, demo):
        self.items = {"base": Project(str(graph.root), graph, demo)}
        self.config = config
        self.demo = demo
        self.pending = {}
        self.lock = Lock()
        self.import_lock = Lock()

    def get(self, project):
        if project not in self.items:
            raise ValueError("Unknown project.")
        return self.items[project]

    def _stage(self, current, source):
        with TemporaryDirectory(prefix="rf-rag-import-") as tmp:
            directory = Path(tmp) / "sources"
            directory.mkdir()
            label, paths, translations = _files(source, directory)
            graph = current.graph
            if source.kind == "project":
                if source.translations or source.version:
                    raise ValueError("Use the catalog form for translations and library versions.")
                candidate = analyze(directory, graph.catalogs, graph.versions)
                candidate.scenarios = scenarios(directory)
                if not candidate.steps and not candidate.scenarios:
                    raise ValueError("No keywords, tests or scenarios found.")
                return Project(label, candidate, False), None
            catalog = _catalog(source, paths, Path(tmp), translations)
            name = catalog.name.casefold()
            if any(c.name.casefold() == name and c.version == catalog.version for c in graph.catalogs):
                raise ValueError("This library version already exists in this project.")
            # Keep the active version when adding a second snapshot for a comparison.
            pins = dict(graph.versions)
            previous = graph.libraries.get(name, [])
            if len(previous) == 1:
                pins.setdefault(name, previous[0].version)
            candidate = Graph(graph.metadata, [*graph.catalogs, catalog], pins)
            candidate.scenarios = graph.scenarios
            return Project(current.label, candidate, current.demo), catalog

    def preview(self, project, source):
        current = self.get(project)
        with self.import_lock:
            candidate, catalog = self._stage(current, source)
        with self.lock:
            if current is not self.get(project):
                raise ValueError("Project changed. Preview again.")
            # A new preview replaces the previous one for this project.
            self.pending = {k: v for k, v in self.pending.items() if v.project != project}
            token = token_hex(16)
            self.pending[token] = Preview(project, candidate, catalog)
        return dict(token=token, label=candidate.label, stats=statistics(candidate.graph),
                    catalog=catalog.summary() if catalog else None, can_save=bool(catalog and not self.demo))

    def apply(self, project, command):
        with self.lock:
            pending = self.pending.get(command.token)
            if not pending or pending.project != project:
                raise ValueError("Invalid or expired preview.")
            if command.persist:
                if self.demo or not pending.catalog:
                    raise ValueError("Only a non-demo catalog can be saved.")
                save(self.config.catalog_dir, pending.catalog)
            if pending.catalog:
                dest = project
                del self.pending[command.token]
            else:
                if len(self.items) >= MAX_PROJECTS:
                    raise ValueError("Project limit reached. Restart the web server to clear imports.")
                dest = token_hex(12)
                del self.pending[command.token]
            self.items[dest] = pending.candidate
            return dest
