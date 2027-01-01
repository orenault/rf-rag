"""Versioned library acquisition. Passive readers never install or import a package."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

from packaging.version import Version, InvalidVersion

from rf_rag.index.url_source import MAX_DOWNLOAD, DownloadError, download
from rf_rag.index.url_workspace import _safe_path
from .catalog import from_spec
from .static_docs import from_wheel, from_sdist, from_target
from .libraries import bind, Policy
from .profiles import PACKAGES, STANDARD, RF_REFERENCE, _package, canonical, reference

REPO = "MarketSquare/robotframework-browser.org"
BROWSER_LIST = f"https://api.github.com/repos/{REPO}/contents/content/libdoc"
BROWSER_FILES = f"https://raw.githubusercontent.com/{REPO}/main/content/libdoc/"
PYPI = "https://pypi.org/pypi/"
NAME = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
PACKAGE = r"[a-zA-Z0-9](?:[a-zA-Z0-9._-]*[a-zA-Z0-9])?"
RELEASE = r"[0-9][a-zA-Z0-9._+-]{0,79}"
SPEC = frozenset({".json", ".xml", ".libspec"})
RF_NAMES = tuple(lib.name for lib in reference())


def identity(name, package=""):
    name = canonical(name.strip())
    if not re.fullmatch(NAME, name) or len(name) > 160 or name == "Remote":
        raise ValueError("Choose a Python library name, not a path or a remote service.")
    expected = PACKAGES.get(name)
    if expected and package and _package(package) != _package(expected):
        raise ValueError("The package does not match this library.")
    package = expected or package
    if not package or len(package) > 160 or not re.fullmatch(PACKAGE, package):
        raise ValueError("Provide the distribution name as published on PyPI.")
    # Do not let a third-party name masquerade as an RF standard module.
    if name not in STANDARD and _package(package) == "robotframework":
        raise ValueError("Select an RF standard library.")
    return name, _package(package)


def allowlist(values):
    """Pin each executable import to a reviewed distribution, not just a user-supplied label."""
    allowed = set()
    for entry in values:
        name, _, package = entry.partition("=")
        if name == "standard" and not package:
            allowed.add(("standard", "robotframework"))
        else:
            allowed.add(identity(name, package))
    return frozenset(allowed)


def exact(value):
    if not re.fullmatch(RELEASE, value):
        raise ValueError("Select one exact version.")
    try:
        Version(value)
    except InvalidVersion as exc:
        raise ValueError("Invalid version.") from exc
    return value


def _json(url):
    try:
        return json.loads(download(url, require_suffix=False))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid version index.") from exc


def _releases(package):
    data = _json(f"{PYPI}{package}/json")
    if not isinstance(data, dict) or not isinstance(data.get("releases"), dict):
        raise ValueError("Invalid PyPI release list.")
    for version, artifacts in data["releases"].items():
        if isinstance(artifacts, list) and any(isinstance(a, dict) and not a.get("yanked") for a in artifacts):
            try:
                if not Version(exact(version)).is_prerelease:
                    yield version
            except ValueError:
                continue


def _browser_versions():
    data = _json(BROWSER_LIST)
    if not isinstance(data, list):
        raise ValueError("Invalid Browser Libdoc index.")
    for row in data:
        if not isinstance(row, dict) or row.get("type") != "file":
            continue
        match = re.fullmatch(r"Browser-(" + RELEASE + r")\.json", str(row.get("name")))
        if match:
            try:
                yield exact(match[1])
            except ValueError:
                continue


def local_versions(graph, name):
    key = name.casefold()
    local = {lib.version for lib in (*graph.inventory, *graph.exports) if lib.name.casefold() == key}
    if name in RF_NAMES:
        local.add(RF_REFERENCE)
    return local


def versions(graph, name, package="", *, online=False, standard=False):
    """Distinguish a release from an actual published Libdoc."""
    name, package = identity(name, package)
    local = local_versions(graph, name)
    if standard:
        # A partial import may have no BuiltIn catalog for that version.
        counts = {}
        for lib in (*reference(), *graph.exports, *graph.inventory):
            if lib.name in RF_NAMES:
                counts.setdefault(lib.version, {})[lib.name] = len(lib.keywords)
        local.update(counts)
    installed = graph.target.version(package)
    declared = graph.locked.get(package, [])
    published, releases, offline = set(), set(), False
    if online:
        if name == "Browser":
            try:
                published = set(_browser_versions())
            except (DownloadError, ValueError):
                offline = True
        if not published:
            try:
                releases = set(_releases(package))
            except (DownloadError, ValueError):
                offline = True
    candidates = local | published | releases | set(declared)
    if installed:
        candidates.add(installed)

    def order(v):
        try:
            return (1, Version(v), v)
        except InvalidVersion:
            return (0, Version("0"), v)

    items = [dict(version=v, cached=v in local, published=v in published, release=v in releases,
                  installed=v == installed, declared=v in declared)
             for v in sorted(candidates, key=order, reverse=True) if re.fullmatch(RELEASE, v)]
    current = graph.versions.get(name.casefold())
    preferred = current or (declared[0] if len(declared) == 1 else installed)
    if not preferred and standard:
        active = {graph.versions[n.casefold()] for n in RF_NAMES if n.casefold() in graph.versions}
        if len(active) == 1:
            preferred = active.pop()
    if not preferred and name in RF_NAMES:
        preferred = RF_REFERENCE
    if not preferred and len(local) == 1:
        preferred = next(iter(local))
    rf_pins = graph.locked.get("robotframework", [])
    rf = graph.versions.get("builtin") or (rf_pins[0] if len(rf_pins) == 1 else None)
    if standard:
        for item in items:
            item["counts"] = counts.get(item["version"], {})
            item["cached"] = all(n in item["counts"] for n in RF_NAMES)
    return dict(name=name, package=package, versions=items, preferred=preferred, offline=offline,
                installed_version=installed, target=graph.target.label or None,
                rf_version=rf or graph.target.version("robotframework") or RF_REFERENCE)


def market_version(graph, name, package):
    """Use the project's version when known. Only a new library needs remote discovery."""
    from .profiles import REPOSITORIES

    if not REPOSITORIES.get(name, "").casefold().startswith("marketsquare/"):
        raise ValueError("Quick import is for mapped MarketSquare libraries only.")
    pins = graph.locked.get(package, [])
    if len(pins) > 1:
        raise ValueError("Choose the exact version for this project.")
    selected = graph.versions.get(name.casefold()) or (pins[0] if pins else graph.target.version(package))
    if selected:
        return selected
    listing = versions(graph, name, package, online=True)
    for item in listing["versions"]:
        if item["published"] or item["release"]:
            return item["version"]
    raise ValueError("No published version found. Choose an exact version.")


def _checked(lib, name, package, version, source):
    if lib.name.casefold() != name.casefold() or lib.version != version:
        raise ValueError("The Libdoc does not match the requested library and version.")
    return lib.model_copy(update={"name": name, "package": package, "source": source})


def _file(data, filename, name, package, version, source):
    with TemporaryDirectory(prefix="rf-rag-spec-") as tmp:
        path = Path(tmp) / filename
        path.write_bytes(data)
        return _checked(from_spec(path), name, package, version, source)


def _wheel(name, package, version):
    """Prefer a published spec, otherwise read static definitions without executing Python."""
    metadata = _json(f"{PYPI}{package}/{version}/json")
    info = metadata.get("info") if isinstance(metadata, dict) else None
    if not isinstance(info, dict) or _package(str(info.get("name"))) != package or info.get("version") != version:
        raise ValueError("PyPI returned a different distribution or version.")
    artifacts = metadata.get("urls")
    if not isinstance(artifacts, list):
        raise ValueError("Invalid PyPI release metadata.")
    wheels = [a for a in artifacts if isinstance(a, dict) and a.get("packagetype") == "bdist_wheel"
              and not a.get("yanked") and isinstance(a.get("size"), int) and 0 < a["size"] <= MAX_DOWNLOAD]
    sources = [a for a in artifacts if isinstance(a, dict) and a.get("packagetype") == "sdist"
               and not a.get("yanked") and isinstance(a.get("size"), int) and 0 < a["size"] <= MAX_DOWNLOAD
               and str(a.get("filename")).endswith((".tar.gz", ".zip"))]
    if not wheels and not sources:
        return None
    item = min(wheels or sources, key=lambda a: (not str(a.get("filename")).endswith("-none-any.whl"), a["size"]))
    url = str(item.get("url"))
    if urlsplit(url).netloc != "files.pythonhosted.org":
        raise ValueError("Unexpected wheel host.")
    raw = download(url, extra_suffixes=frozenset({".whl", ".gz"}))
    digest = item.get("digests")
    if not isinstance(digest, dict) or sha256(raw).hexdigest() != digest.get("sha256"):
        raise ValueError("Distribution SHA-256 mismatch.")
    try:
        if not wheels:
            return from_sdist(raw, name, package, version, digest["sha256"],
                              zipped=item["filename"].endswith(".zip"))
        with ZipFile(BytesIO(raw)) as z:
            members = z.infolist()
            if len(members) > 10000:
                raise ValueError("Too many wheel entries.")
            matches = []
            size = 0
            for member in members:
                path = PurePosixPath(member.orig_filename)
                if (path.suffix.lower() not in SPEC or
                        (path.stem.casefold() not in {name.casefold(), name.split(".")[-1].casefold(), "libdoc"}
                         and not path.name.lower().endswith(".libspec"))):
                    continue
                _safe_path(member.orig_filename)
                size += member.file_size
                if size > MAX_DOWNLOAD or len(matches) >= 16:
                    raise ValueError("Too many or oversized library specifications.")
                try:
                    spec = _file(z.read(member), "libdoc" + path.suffix, name, package, version,
                                 f"PyPI: {package} {version} · {path.name}")
                except (ValueError, RecursionError):
                    continue
                matches.append(spec)
            if len(matches) > 1:
                raise ValueError("Several Libdocs match; choose an export explicitly.")
            if matches:
                return matches[0]
            return from_wheel(z, name, package, version, digest["sha256"])
    except (BadZipFile, RuntimeError, NotImplementedError, EOFError) as exc:
        raise ValueError("Cannot read this wheel.") from exc


def fetch(graph, name, version, package="", *, trusted=False, python=None, rf_version=None):
    """Never change the project on an incomplete acquisition."""
    name, package = identity(name, package)
    version = exact(version)
    if version in local_versions(graph, name):
        matches = [c for c in (*graph.inventory, *graph.exports)
                   if c.name.casefold() == name.casefold() and c.version == version]
        if matches:
            if matches[0].package and _package(matches[0].package) != package:
                raise ValueError("The locally saved distribution does not match.")
            if matches[0].origin != "static" or not trusted:
                return matches[0]
        else:
            return next(c for c in reference() if c.name == name)
    if not trusted and name not in STANDARD:
        lib = from_target(graph.target, name, package, version)
        if lib:
            return lib
    if name == "Browser" and not (trusted and python):
        url = BROWSER_FILES + f"Browser-{version}.json"
        try:
            raw = download(url, extra_suffixes=SPEC)
        except DownloadError as exc:
            if "HTTP 404" not in str(exc) and not trusted:
                raise
        else:
            return _file(raw, "Browser.json", name, package, version, url)
    if name not in STANDARD and not (trusted and python):
        try:
            lib = _wheel(name, package, version)
        except DownloadError as exc:
            if not trusted and "HTTP 404" not in str(exc):
                raise
        else:
            if lib and (not trusted or lib.origin == "libdoc"):
                return lib
    if not trusted:
        return None
    from .capture import capture, interpreter
    if python:
        from .environment import inspect_target
        target_version = inspect_target(python).version(package)
        if target_version != version:
            raise ValueError("The selected environment does not contain this exact version.")
    else:
        rf_version = version if name in STANDARD else exact(rf_version or RF_REFERENCE)
    packages = [] if name in STANDARD else [f"{package}=={version}"]
    with interpreter(python, None if python else rf_version, [] if python else packages, wheels_only=True) as exe:
        result = capture(exe, [name], package_map={name: package})
    lib = result["libraries"][0]
    return _checked(lib, name, package, version, f"Libdoc: {package} {version} · RF {result['robotframework']}")


def activate(graph, exports, *, keep_active=False):
    """Import a batch atomically. Browsing a second version need not change the active pin."""
    if not exports:
        raise ValueError("No documentation to activate.")
    inventory = list(graph.inventory)
    old = graph.policy or Policy()
    selected, hidden, excluded = dict(old.selected), set(old.hidden), set(old.excluded)
    if not graph.managed:
        for lib in graph.catalogs:
            key = lib.name.casefold()
            if len(graph.libraries[key]) == 1:
                selected.setdefault(key, lib.version)
    if len({c.name.casefold() for c in exports}) != len(exports):
        raise ValueError("Choose only one version per library.")
    for lib in exports:
        key = lib.name.casefold()
        if lib not in inventory and lib not in graph.exports and lib not in reference():
            inventory = [c for c in inventory if not (
                c.origin == "static" and lib.origin == "libdoc" and c.name.casefold() == key
                and c.version == lib.version and c.package == lib.package)]
            inventory.append(lib)
        selected[key] = graph.versions.get(key, lib.version) if keep_active else lib.version
        hidden.discard(key)
        excluded.discard(key)
    bundled = set(old.reference_libraries)
    bundled.update(k for k, v in graph.versions.items() if v == RF_REFERENCE)
    bundled.update(c.name.casefold() for c in exports if c in reference())
    policy = old.model_copy(update=dict(selected=selected, hidden=tuple(sorted(hidden)),
                                        excluded=tuple(sorted(excluded)), reference_libraries=tuple(sorted(bundled))))
    candidate = bind(graph.metadata, inventory, graph.requested, policy=policy,
                     locked=graph.locked, exports=graph.exports, target=graph.target)
    if any(candidate.versions.get(c.name.casefold()) != selected[c.name.casefold()]
           or (c.name.casefold(), c.version) not in candidate.availability for c in exports):
        raise ValueError("Conflicting exports. The previous version is unchanged.")
    candidate.scenarios = graph.scenarios
    candidate.policy = policy.model_copy(update={"attached": dict(candidate.versions)})
    return candidate


def acquire(graph, name, version, package="", *, trusted=False, python=None, rf_version=None, libraries=None):
    """One exact RF version and one activation, for the full set or a nonempty subset."""
    names = RF_NAMES if name == "standard" else (name,)
    if libraries is not None:
        if (name != "standard" or not isinstance(libraries, (list, tuple)) or not libraries
                or any(n not in RF_NAMES for n in libraries) or len(set(libraries)) != len(libraries)):
            raise ValueError("Choose distinct RF standard libraries with keywords, or omit libraries for all.")
        names = tuple(libraries)
    version = exact(version)
    if name == "standard" and any(version not in local_versions(graph, n) for n in names):
        if not trusted:
            return []
        from .capture import interpreter, capture, standard_names
        if python:
            from .environment import inspect_target
            if inspect_target(python).version("robotframework") != version:
                raise ValueError("This interpreter does not contain the exact RF version.")
        with interpreter(python, None if python else exact(version), [], wheels_only=True) as exe:
            available = standard_names(exe)
            if libraries is None:
                names = available
            elif not set(names).issubset(available):
                raise ValueError("A selected library is unavailable in this RF version. Nothing added.")
            result = capture(exe, names)
        if (result["missing"] or result["robotframework"] != version
                or {lib.name for lib in result["libraries"]} != set(names)
                or any(lib.version != version for lib in result["libraries"])):
            raise ValueError("Incomplete RF documentation. No profile was added.")
        return result["libraries"]
    libs = []
    for label in names:
        lib = fetch(graph, label, version, package, trusted=trusted, python=python, rf_version=rf_version)
        if not lib:
            return []
        libs.append(lib)
    return libs


def commit(graph, directory, exports, *, persist, keep_active=False):
    from .catalog import save
    from .libraries import write_policy
    candidate = activate(graph, exports, keep_active=keep_active)
    if persist:
        for lib in exports:
            if lib not in graph.exports and lib not in reference():
                save(directory, lib)
        write_policy(directory, graph.root, candidate.policy)
    return candidate


def collect(graph, config, name, version, package="", *, trusted=False, rf_version=None, libraries=None):
    """Common acquisition path. Use the nominated venv only for an exact, trusted match."""
    standard = name == "standard"
    label, package = identity("BuiltIn" if standard else name, package)
    python = config.target_python if trusted and graph.target.version(package) == version else None
    return acquire(graph, "standard" if standard else label, version, package,
                   trusted=trusted, python=python, rf_version=rf_version, libraries=libraries)


def report(candidate, exports):
    rows = [dict(candidate.catalog_info(lib), availability=candidate.availability[lib.name.casefold(), lib.version])
            for lib in exports]
    return dict(status="ready", libraries=rows, keywords=sum(len(c.keywords) for c in exports))


def import_library(name, version, *, root=".", package="", config=None, trusted=False, rf_version=None, libraries=None):
    """Activate a library or a subset of the standard set in a workspace, not in the service Python."""
    from .workspace import workspace
    from .libraries import _lock
    from rf_rag.config.settings import Settings

    config = config or Settings()
    with _lock:
        graph = workspace(root, config)
        exports = collect(graph, config, name, version, package, trusted=trusted, rf_version=rf_version,
                          libraries=libraries)
        if not exports:
            raise ValueError("No matching Libdoc or static keywords. Use a trusted Libdoc collector.")
        candidate = commit(graph, config.catalog_dir, exports, persist=True)
        return report(candidate, exports)
