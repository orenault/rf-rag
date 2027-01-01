"""Explicit imports, isolated from the selected project and the general indexing API."""
import base64
import json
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

from rf_rag.analysis.catalog import Bundle, Catalog, from_spec, read_bundle, save, _read
from rf_rag.analysis.libraries import bind, update, write_policy, translate
from rf_rag.analysis import acquisition
from rf_rag.analysis.catalog import load
from rf_rag.analysis.environment import inspect_target
from rf_rag.analysis.profiles import MANIFESTS, profile_list
from rf_rag.analysis.project_store import register, saved_projects, forget
from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.analysis.explorer import Explorer
from rf_rag.analysis.features import scenarios
from rf_rag.analysis.graph import Graph
from rf_rag.analysis.insights import statistics
from rf_rag.fs.file_walker import DEFAULT_EXCLUDES
from rf_rag.index.url_source import MAX_DOWNLOAD, RF_SUFFIXES, DownloadError, RemoteNotFound, download, validate_url
from rf_rag.index.url_workspace import MAX_FILES, NoSources, _safe_path, _write_archive

SPEC = {".json", ".libspec", ".xml"}
PROJECT = RF_SUFFIXES | {".feature"} | SPEC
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


class LibraryAction(Input):
    action: Literal["profile", "hide", "show", "remove", "add", "purge", "forget", "translate"]
    name: str = Field(default="", max_length=256)
    version: str = Field(default="", max_length=80)
    confirm: bool = False
    translation: TranslationFile | None = None


class LibraryChoice(Input):
    name: str = Field(min_length=1, max_length=160)
    package: str = Field(default="", max_length=160)
    version: str = Field(default="", max_length=80)
    online: bool = False
    latest: bool = Field(default=False, strict=True)
    libraries: list[str] | None = Field(default=None, min_length=1, max_length=32)
    generate: bool = Field(default=False, strict=True)
    consent: str = Field(default="", max_length=242)
    rf_version: str = Field(default="", max_length=80)


class Confirm(Input):
    token: str = Field(pattern=r"^[a-f0-9]{32}$")
    persist: bool = False


class RepositoryError(ValueError):
    """Expose a stable message key for the web client and a readable API detail."""
    def __init__(self, code, message, ref=""):
        self.code, self.ref = code, ref
        super().__init__(message)


def _default_branch(host, path):
    # Only use a branch name; never follow URLs supplied by repository metadata.
    endpoint = (f"https://api.github.com/repos/{path}" if host == "github.com"
                else f"https://gitlab.com/api/v4/projects/{quote(path, safe='')}")
    try:
        info = json.loads(download(endpoint, require_suffix=False))
    except RemoteNotFound as exc:
        raise RepositoryError("repoNotFound", "Public repository not found. Check the URL.") from exc
    except (DownloadError, ValueError, RecursionError) as exc:
        raise RepositoryError("defaultUnavailable", "Cannot read the default branch. Enter a branch explicitly.") from exc
    branch = info.get("default_branch") if isinstance(info, dict) else None
    if not isinstance(branch, str) or not branch or len(branch) > 160:
        raise RepositoryError("defaultUnavailable", "No usable default branch. Enter a branch explicitly.")
    return branch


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
    path = "/".join(parts)
    base = f"https://{host}/{path}"
    ref = source.ref
    if source.kind == "catalog":
        file = _safe_path(source.file_path)
        if file.suffix.lower() not in SPEC:
            raise ValueError("Specify the path to the Libdoc within the repository.")
    elif source.file_path:
        raise ValueError("Project imports use the repository archive.")
    if not ref and source.ref_type == "branch":
        ref = _default_branch(host, path)
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.\-/]*", ref) or ".." in ref
            or any(not p or p.startswith(".") or p.endswith((".", ".lock")) for p in ref.split("/"))):
        raise ValueError("Specify a branch, tag or commit.")
    if source.ref_type == "commit" and not re.fullmatch(r"[0-9a-fA-F]{40}", ref):
        raise ValueError("Use a full 40-character commit SHA.")
    if source.kind == "catalog":
        filename = quote(str(file))
        if host == "github.com":
            return f"https://raw.githubusercontent.com/{path}/{ref}/{filename}", ref
        return f"{base}/-/raw/{ref}/{filename}", ref
    if host == "github.com":
        prefix = {"branch": "refs/heads/", "tag": "refs/tags/", "commit": ""}[source.ref_type]
        return f"{base}/archive/{prefix}{ref}.zip", ref
    return f"{base}/-/archive/{ref}/{parts[-1]}-{ref.replace('/', '-')}.zip", ref


def _files(source, directory):
    ref = ""
    suffixes = PROJECT | {".zip"} if source.kind == "project" else SPEC
    if source.source == "local":
        if not source.files or source.url or source.ref or source.file_path:
            raise ValueError("Select local files only.")
        files = [(f.name, base64.b64decode(f.data, validate=True)) for f in source.files]
        label = files[0][0].split("/")[0] if len(files) == 1 or "/" in files[0][0] else "Local"
    else:
        if source.files or not source.url or (source.source == "url" and (source.file_path or source.ref)):
            raise ValueError("Use an HTTPS file or a public project archive.")
        url, ref = (source.url, "") if source.source == "url" else repository_url(source)
        name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
        if Path(name).suffix.lower() not in suffixes:
            raise ValueError("Choose a supported file type.")
        try:
            data = download(url, extra_suffixes=frozenset({".feature"} | SPEC))
        except RemoteNotFound as exc:
            if not ref:
                raise
            if source.kind == "catalog":
                raise RepositoryError("libdocNotFound", f"Libdoc or reference not found: {ref}.", ref) from exc
            raise RepositoryError("refNotFound", f"Repository or reference not found: {ref}.", ref) from exc
        files = [(name, data)]
        label = source.url if not ref else f"{source.url} · {ref}"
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
        if (not raw or (suffix not in suffixes and not (source.kind == "project" and path.name in MANIFESTS))
                or str(path).casefold() in seen
                or DEFAULT_EXCLUDES.intersection(path.parts)):
            raise ValueError("Empty, duplicate, excluded or unsupported source.")
        seen.add(str(path).casefold())
        if suffix == ".zip":
            if len(files) != 1:
                raise ValueError("Choose a single ZIP archive.")
            try:
                _write_archive(raw, directory, suffixes=PROJECT, names=MANIFESTS)
            except NoSources as exc:
                if not ref:
                    raise
                raise RepositoryError("emptyRef", f"No RF sources in archive for {ref}.", ref) from exc
            paths.extend(p for p in directory.rglob("*") if p.is_file())
        else:
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as fp:
                fp.write(raw)
            paths.append(target)
    return label, paths, translations, ref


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
    path = paths[0]
    if path.suffix.lower() == ".json" and _read(path)[0].get("format") == "rf-rag/catalog-v1":
        if source.version or bundles:
            raise ValueError("A portable catalog cannot be combined with version or translation overrides.")
        return read_bundle(path)
    return [from_spec(path, source.version or None, tuple(bundles))]


@dataclass
class Project:
    label: str
    graph: Graph
    demo: bool
    persisted: bool = False

    @cached_property
    def explorer(self):
        return Explorer(self.graph)


@dataclass
class Preview:
    project: str
    candidate: Project
    catalogs: list[Catalog]


class Projects:
    """Opt-in storage only; never take a server path from the browser."""
    def __init__(self, graph, config, demo, allow_libdoc=()):
        self.items = {"base": Project(str(graph.root), graph, demo)}
        if not demo:
            for ident, label, saved in saved_projects(config.catalog_dir, config.library_versions, graph.target):
                self.items[ident] = Project(label, saved, False, True)
        self.config = config
        self.allow_libdoc = acquisition.allowlist(allow_libdoc)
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
            label, paths, translations, ref = _files(source, directory)
            graph = current.graph
            if source.kind == "project":
                if source.translations or source.version:
                    raise ValueError("Use the catalog form for translations and library versions.")
                meta = build_workspace_metadata(directory, plugins=False, languages=self.config.robot_languages)
                inventory = graph.catalogs if self.demo else graph.inventory
                candidate = bind(meta, inventory, self.config.library_versions, managed=True, target=None if self.demo else graph.target)
                candidate.scenarios = scenarios(directory)
                if not candidate.steps and not candidate.scenarios:
                    if ref:
                        raise RepositoryError("emptyRef", f"No tests, keywords or scenarios found in {ref}.", ref)
                    raise ValueError("No keywords, tests or scenarios found.")
                return Project(label, candidate, False), []
            catalogs = _catalog(source, paths, Path(tmp), translations)
            pins = dict(graph.versions)
            inventory = list(getattr(graph, "inventory", graph.catalogs))
            for catalog in catalogs:
                name = catalog.name.casefold()
                if any(c.name.casefold() == name and c.version == catalog.version for c in graph.catalog_versions):
                    raise ValueError("This library version already exists in this project.")
                previous = graph.libraries.get(name, [])
                if len(previous) == 1:
                    pins.setdefault(name, previous[0].version)
                if not any(c.name.casefold() == name and c.version == catalog.version for c in inventory):
                    inventory.append(catalog)
            if self.demo:
                candidate = Graph(graph.metadata, inventory, pins)
            else:
                policy = graph.policy
                if policy is not None:
                    chosen = dict(policy.selected)
                    for lib in catalogs:
                        chosen.setdefault(lib.name.casefold(), lib.version)
                    policy = policy.model_copy(update={"selected": chosen})
                candidate = bind(graph.metadata, inventory, pins, policy=policy,
                                 locked=graph.locked, exports=graph.exports, managed=graph.managed, target=graph.target)
            candidate.scenarios = graph.scenarios
            return Project(current.label, candidate, current.demo, current.persisted), catalogs

    def preview(self, project, source):
        current = self.get(project)
        with self.import_lock:
            candidate, catalogs = self._stage(current, source)
        with self.lock:
            if current is not self.get(project):
                raise ValueError("Project changed. Preview again.")
            # A new preview replaces the previous one for this project.
            self.pending = {k: v for k, v in self.pending.items() if v.project != project}
            token = token_hex(16)
            self.pending[token] = Preview(project, candidate, catalogs)
        return dict(token=token, label=candidate.label, stats=statistics(candidate.graph),
                    catalog=catalogs[0].summary() if len(catalogs) == 1 else None,
                    catalogs=[lib.summary() for lib in catalogs], dependencies=candidate.graph.dependencies,
                    can_save=not self.demo)

    def apply(self, project, command):
        with self.lock:
            pending = self.pending.get(command.token)
            if not pending or pending.project != project:
                raise ValueError("Invalid or expired preview.")
            if command.persist and self.demo:
                raise ValueError("The demo cannot write to disk.")
            if pending.catalogs:
                if command.persist:
                    for lib in pending.catalogs:
                        save(self.config.catalog_dir, lib)
                    graph = pending.candidate.graph
                    if graph.policy is not None:
                        policy = graph.policy.model_copy(update={"attached": dict(graph.versions)})
                        write_policy(self.config.catalog_dir, graph.root, policy)
                dest = project
                del self.pending[command.token]
            else:
                if len(self.items) >= MAX_PROJECTS:
                    raise ValueError("Project limit reached. Restart the web server to clear imports.")
                dest = token_hex(12)
                if command.persist:
                    item = pending.candidate
                    item.graph = register(self.config.catalog_dir, dest, item.label, item.graph)
                    item.persisted = True
                del self.pending[command.token]
            self.items[dest] = pending.candidate
            return dest

    def choice(self, project, cmd, *, list_versions):
        if self.demo:
            raise ValueError("The demo cannot change catalogs.")
        # Refresh external CLI imports and target metadata, but retain session-only exports.
        with self.import_lock:
            current = self.get(project)
            original = current.graph
            directory = self.config.catalog_dir
            persist = current.persisted or project == "base"
            cached = load(directory)
            known = {(c.name.casefold(), c.version) for c in cached}
            cached.extend(c for c in original.inventory if (c.name.casefold(), c.version) not in known)
            graph = bind(original.metadata, cached, original.requested, policy=original.policy,
                         locked=original.locked, exports=original.exports, managed=original.managed,
                         target=inspect_target(self.config.target_python))
            standard = cmd.name == "standard"
            name, package = acquisition.identity("BuiltIn" if standard else cmd.name, cmd.package)
            permitted = ("standard" if standard else name, package) in self.allow_libdoc
            if cmd.latest:
                if list_versions or cmd.version or cmd.generate or cmd.consent or cmd.libraries is not None:
                    raise ValueError("Quick import requires a passive request without a version.")
                cmd = cmd.model_copy(update={"version": acquisition.market_version(graph, name, package)})
            if list_versions:
                if cmd.libraries is not None:
                    raise ValueError("Select libraries when importing, not when listing versions.")
                result = acquisition.versions(graph, name, package, online=cmd.online, standard=standard)
                result["generate"] = permitted
                result["can_generate"] = not self.allow_libdoc or permitted
                return result
            if cmd.consent and (not cmd.generate or cmd.consent != f"{package}=={cmd.version}"):
                raise ValueError("Confirm the exact distribution and version.")
            if cmd.generate and not permitted and (self.allow_libdoc or not cmd.consent):
                raise ValueError("Generation is not authorised for this library.")
            libs = acquisition.collect(graph, self.config, "standard" if standard else name,
                                       cmd.version, package, trusted=cmd.generate, rf_version=cmd.rf_version or None,
                                       libraries=cmd.libraries)
            if not libs:
                return dict(status="no_export", name=name, version=cmd.version, package=package)
            with self.lock:
                if current is not self.get(project):
                    raise ValueError("Project changed. Choose the library again.")
                candidate = acquisition.commit(graph, directory, libs, persist=persist, keep_active=True)
                candidate.scenarios = original.scenarios
                self.items[project] = Project(current.label, candidate, False, current.persisted)
                self.pending = {k: v for k, v in self.pending.items() if v.project != project}
                return dict(project=project, **acquisition.report(candidate, libs))

    def libraries(self, project):
        item = self.get(project)
        graph = item.graph
        inventory = getattr(graph, "inventory", graph.catalogs)
        return dict(profiles=profile_list(), dependencies=graph.dependencies,
                    target=getattr(getattr(graph, "target", None), "label", "") or None,
                    available=[c.summary() for c in inventory], active=[c.summary() for c in graph.catalogs],
                    versions=[graph.catalog_info(c) for c in graph.catalog_versions],
                    persisted=item.persisted, readonly=self.demo, base=project == "base")

    def change(self, project, cmd):
        with self.lock:
            if self.demo:
                raise ValueError("The demo cannot change catalogs.")
            current = self.get(project)
            graph = current.graph
            directory = self.config.catalog_dir
            persist = current.persisted or project == "base"
            if cmd.action in {"purge", "forget"} and not cmd.confirm:
                raise ValueError("Explicit confirmation required.")
            if cmd.action == "forget":
                if project == "base":
                    raise ValueError("The base project cannot be removed.")
                if current.persisted:
                    forget(directory, project)
                del self.items[project]
                target = "base"
            else:
                target = project
                if cmd.action == "purge":
                    for key, other in self.items.items():
                        if key != project and any(lib.name.casefold() == cmd.name.casefold()
                                                  and lib.version == cmd.version
                                                  for lib in other.graph.catalogs):
                            raise ValueError("Another open project still references this version.")
                if cmd.action == "translate":
                    if not cmd.translation:
                        raise ValueError("Choose a translation file.")
                    tr = cmd.translation
                    with TemporaryDirectory(prefix="rf-rag-translation-") as tmp:
                        file = Path(tmp) / "translation.json"
                        file.write_bytes(base64.b64decode(tr.file.data, validate=True))
                        new = translate(graph, directory, cmd.name, cmd.version,
                                        Bundle(tr.language, tr.version, file), persist=persist)
                else:
                    new = update(graph, directory, cmd.action, cmd.name, cmd.version or None, persist=persist)
                self.items[project] = Project(current.label, new, False, current.persisted)
            self.pending = {k: v for k, v in self.pending.items() if v.project != project}
            return target
