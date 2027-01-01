"""Resolve a workspace against passive exports. No downloads, imports or installers here."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from threading import RLock

from pydantic import Field

from .catalog import Catalog, Record, Translation, from_spec, load, select, snapshot_path
from .environment import Environment, annotate
from .profiles import _package, PACKAGES, PROFILES, RF_REFERENCE, canonical, pins, reference, requirements
from rf_rag.fs.file_walker import scan_workspace


_lock = RLock()


class Policy(Record):
    # A missing policy preserves the legacy global catalog for standalone workspaces.
    selected: dict[str, str] = Field(default_factory=dict)
    requested: tuple[str, ...] = ()
    hidden: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    attached: dict[str, str] = Field(default_factory=dict)
    # The bundled RF exports are not re-written to disk on import.
    reference_libraries: tuple[str, ...] = ()
    translations: dict[str, dict[str, tuple[Translation, ...]]] = Field(default_factory=dict)


def _identity(lib):
    # Bind translations to the precise native content, not just its advertised version.
    native = [(k.name, k.method, k.args, k.doc, k.deprecated) for k in lib.keywords]
    return sha256(json.dumps([lib.name.casefold(), lib.version, native]).encode()).hexdigest()


def translated(lib, policy):
    if not policy or not policy.translations:
        return lib
    mapping = policy.translations.get(_identity(lib))
    if not mapping:
        return lib
    entries = [kw.model_copy(update={"translations": (*kw.translations, *mapping.get(kw.key, ()))})
               for kw in lib.keywords]
    return Catalog(**{**lib.model_dump(), "keywords": entries})


def policy_file(directory, root):
    key = sha256(str(Path(root).resolve()).encode("utf-8")).hexdigest()
    return directory.expanduser() / "projects" / (key + ".policy.json")


def read_policy(directory, root):
    target = policy_file(directory, root)
    if target.is_symlink():
        raise ValueError("Invalid project policy.")
    return Policy.model_validate_json(target.read_bytes()) if target.exists() else None


def write_policy(directory, root, policy):
    target = policy_file(directory, root)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(policy.model_dump_json().encode())
    try:
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def project_pins(root):
    versions = pins(root)
    if not versions:
        # A GitHub/GitLab archive typically wraps the repository in one directory.
        dirs = [p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")]
        if len(dirs) == 1:
            versions = pins(dirs[0])
    return versions


def _specs(root, names):
    """Only passive library exports; an arbitrary JSON file is not a library."""
    found = []
    files = scan_workspace(root, {"specs": [".json", ".xml", ".libspec"]})["specs"]
    for path in sorted(files):
        if (path.is_symlink() or path.name.endswith(".snapshot.json")
                or path.stat().st_size > 32 * 1024 * 1024):
            continue
        if path.suffix.lower() == ".json":
            try:
                payload = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError, RecursionError):
                continue
            if not isinstance(payload, dict) or not {"keywords", "name"} <= payload.keys():
                continue
            if not isinstance(payload["name"], str) or payload["name"].casefold() not in names:
                continue
        try:
            lib = from_spec(path)
        except (ValueError, OSError, RecursionError):
            continue
        if lib.name.casefold() in names:
            found.append(lib.model_copy(update={"source": path.relative_to(root).as_posix()}))
    return found


def resolve(meta, catalogs, versions=None, *, policy=None, locked=None, exports=None, managed=False):
    """Only exact pins, explicit selections or a unique candidate may bind a library."""
    rows = requirements(meta)
    required = {item["name"].casefold(): item for item in rows if item["kind"] == "library"}
    policy = policy or Policy()
    chosen = {k.casefold(): v for k, v in (versions or {}).items()}
    chosen.update(policy.selected)
    wanted = set(required) | set(chosen) | set(policy.requested) | set(policy.excluded) | set(policy.hidden)
    if locked is None:
        locked = project_pins(meta.root)
    if exports is None:
        exports = _specs(meta.root, wanted) if wanted else []
    lookup = {}
    conflicts = set()
    for lib in [*catalogs, *exports]:
        key = lib.name.casefold(), lib.version
        if key in lookup and [kw.model_copy(update={"translations": ()}) for kw in lookup[key].keywords] != [
                kw.model_copy(update={"translations": ()}) for kw in lib.keywords]:
            conflicts.add(key)
        lookup.setdefault(key, lib)
    use_reference = (RF_REFERENCE in chosen.values() or locked.get("robotframework") == [RF_REFERENCE]
                     or policy.reference_libraries)
    for lib in reference() if use_reference else ():
        key = lib.name.casefold(), lib.version
        if key[0] in wanted and (key[0] in policy.reference_libraries or chosen.get(key[0]) == RF_REFERENCE
                or (not chosen.get(key[0]) and locked.get("robotframework") == [RF_REFERENCE])):
            lookup.setdefault(key, lib)
    visible = []
    active = {}
    available = {}
    for (name, version), item in lookup.items():
        available.setdefault(name, []).append(version)
        if name not in wanted and managed:
            continue
        if name not in policy.hidden and name not in policy.excluded:
            visible.append(translated(item, policy))
    for name in sorted(wanted):
        row = required.get(name)
        if row is None:
            label = next((lib.name for lib in lookup.values() if lib.name.casefold() == name), canonical(name))
            row = dict(name=label, package=PACKAGES.get(label), sites=[], kind="library")
            rows.append(row)
        versions_found = sorted(available.get(name, []))
        hints = {lookup[name, v].package for v in versions_found if lookup[name, v].package}
        package = row["package"] or (next(iter(hints)) if len(hints) == 1 else None)
        row["package"] = package
        declared = locked.get(_package(package), []) if package else []
        pin = chosen.get(name)
        if not pin and len(declared) == 1:
            pin = declared[0]
        if name in policy.excluded or name in policy.hidden:
            status = "excluded" if name in policy.excluded else "hidden"
        elif not pin and (len(declared) > 1 or len(versions_found) > 1):
            status = "ambiguous"
        elif pin and pin not in versions_found:
            status = "missing_version"
        elif not versions_found:
            status = "missing"
        elif (name, pin or versions_found[0]) in conflicts:
            status = "conflict"
        else:
            status = "ready"
            pin = pin or versions_found[0]
            active[name] = pin
        row.update(status=status, version=pin, available=versions_found, declared=declared,
                   override=bool(declared and pin and pin not in declared))
        if status != "ready" and (managed or status != "ambiguous"):
            visible = [lib for lib in visible if lib.name.casefold() != name]
        elif managed and status == "ready":
            visible = [lib for lib in visible if lib.name.casefold() != name or lib.version == pin]
    for row in rows:
        row.setdefault("status", row["kind"])
    return visible, active, rows, locked, exports


def bind(meta, catalogs, versions=None, *, policy=None, locked=None, exports=None, managed=False, target=None):
    from .graph import Graph
    args = resolve(meta, catalogs, versions, policy=policy, locked=locked, exports=exports,
                   managed=managed or policy is not None)
    visible, active, rows, pins_used, specs = args
    graph = Graph(meta, visible, active)
    graph.dependencies = rows
    graph.locked = pins_used
    graph.exports = specs
    graph.inventory = list(catalogs)
    graph.comparison = [translated(c, policy) for c in catalogs]
    known = {(c.name.casefold(), c.version) for c in catalogs}
    bundled = [c for c in reference() if policy and c.name.casefold() in policy.reference_libraries]
    for lib in (*specs, *visible, *bundled):
        if (lib.name.casefold(), lib.version) not in known:
            graph.comparison.append(lib if lib in visible else translated(lib, policy))
            known.add((lib.name.casefold(), lib.version))
    if managed or policy is not None:
        graph.include_history()
    graph.managed = managed or policy is not None
    graph.policy = policy
    graph.requested = versions or {}
    return annotate(graph, target or Environment())


def adjust(graph, action, name, version=None):
    """A project-level change never modifies the original RF sources."""
    old = graph.policy or Policy()
    selected, hidden, excluded = dict(old.selected), set(old.hidden), set(old.excluded)
    requested = set(old.requested)
    key = canonical(name).casefold()
    inventory = {c.name.casefold() for c in [*graph.inventory, *graph.exports, *reference()]}
    known = inventory | {row["name"].casefold() for row in graph.dependencies} | hidden | excluded
    if action == "sync":
        pass
    elif action == "profile":
        if name not in PROFILES:
            raise ValueError("Unknown profile.")
        if version and name != "standard":
            raise ValueError("Choose a version per third-party library.")
        for label in PROFILES[name]:
            if label == "Remote":
                continue
            k = label.casefold()
            hidden.discard(k)
            excluded.discard(k)
            requested.add(k)
            if name == "standard":
                locked = graph.locked.get("robotframework", [])
                if version or not locked:
                    selected[k] = version or RF_REFERENCE
            # For third-party groups, resolve against the exact lock or a unique export.
    elif key not in known:
        raise ValueError("Unknown library.")
    elif action == "add":
        if not version:
            raise ValueError("Choose a version.")
        if not (version == RF_REFERENCE and any(c.name.casefold() == key for c in reference())):
            select([*graph.inventory, *graph.exports], name, version)
        requested.add(key)
        selected[key] = version
        hidden.discard(key)
        excluded.discard(key)
    elif action == "hide":
        hidden.add(key)
    elif action == "show":
        hidden.discard(key)
        excluded.discard(key)
    elif action == "purge" and key in graph.versions and version != graph.versions[key]:
        # Purging a historical version must never deactivate the selected version.
        selected[key] = graph.versions[key]
    elif action in {"remove", "purge"}:
        selected.pop(key, None)
        requested.discard(key)
        hidden.discard(key)
        excluded.add(key)
    else:
        raise ValueError("Unknown library action.")
    # Keep a legacy workspace's explicit catalog choices when switching to managed mode.
    if action != "sync" and graph.policy is None and not graph.managed:
        for lib in graph.catalogs:
            k = lib.name.casefold()
            if k not in excluded and k not in selected and len(graph.libraries[k]) == 1:
                selected[k] = lib.version
    bundled = set(old.reference_libraries)
    for pins in (graph.versions, selected):
        bundled.update(k for k, v in pins.items() if v == RF_REFERENCE)
    policy = Policy(selected=selected, requested=sorted(requested), hidden=sorted(hidden),
                    reference_libraries=sorted(bundled),
                    excluded=sorted(excluded), translations=old.translations)
    new = bind(graph.metadata, graph.inventory, graph.requested, policy=policy, locked=graph.locked,
               exports=graph.exports, target=graph.target)
    new.scenarios = graph.scenarios
    if action == "add" and new.versions.get(key) != version:
        raise ValueError("This library cannot be activated with the selected version.")
    if action == "profile" and any(n.casefold() not in new.versions for n in PROFILES[name] if n != "Remote"):
        raise ValueError("Choose a version with documentation for each library before adding this profile.")
    new.policy = policy.model_copy(update={"attached": dict(new.versions)})
    return new


def translate(graph, directory, name, version, bundle, *, persist):
    from .catalog import from_json
    lib = select(graph.catalogs, name, version)
    with tempfile.TemporaryDirectory(prefix="rf-rag-translation-") as tmp:
        source = Path(tmp) / "lib.json"
        source.write_text(lib.model_dump_json(), encoding="utf-8")
        imported = from_json(source, bundles=(bundle,))
    old = graph.policy or Policy()
    overlay = dict(old.translations)
    mapping = dict(overlay.get(_identity(lib), {}))
    for kw, translated_kw in zip(lib.keywords, imported.keywords, strict=True):
        if translated_kw.translations:
            mapping[kw.key] = (*mapping.get(kw.key, ()), *translated_kw.translations)
    overlay[_identity(lib)] = mapping
    base = adjust(graph, "sync", "")
    policy = base.policy.model_copy(update={"translations": overlay})
    new = bind(graph.metadata, graph.inventory, graph.requested, policy=policy, locked=graph.locked,
               exports=graph.exports, target=graph.target)
    new.scenarios = graph.scenarios
    if persist:
        write_policy(directory, graph.root, policy)
    return new


def update(graph, directory, action, name, version=None, *, persist=True):
    """Apply a change to the graph and its policy without mutating foreign projects."""
    with _lock:
        if action == "purge" and not persist:
            raise ValueError("Purge requires a registered workspace.")
        if action == "purge" and not version:
            raise ValueError("Specify the version to purge.")
        new = adjust(graph, action, name, version)
        if action == "purge":
            lib = select(load(directory), name, version)
            translations = dict(new.policy.translations)
            translations.pop(_identity(lib), None)
            policy = new.policy.model_copy(update={"translations": translations})
            remaining = [c for c in new.inventory if (c.name.casefold(), c.version) != (name.casefold(), version)]
            new = bind(graph.metadata, remaining, graph.requested, policy=policy, locked=graph.locked,
                       exports=graph.exports, target=graph.target)
            new.scenarios = graph.scenarios
            purge(directory, graph.root, name, version)
        if persist:
            write_policy(directory, graph.root, new.policy)
        return new


def purge(directory, root, name, version):
    """Delete a saved snapshot only. Do not remove any source, installed package or other version."""
    lib = select(load(directory), name, version)
    target = snapshot_path(directory, lib)
    current = policy_file(directory, root)
    for path in current.parent.glob("*.policy.json"):
        if path == current:
            continue
        policy = Policy.model_validate_json(path.read_bytes())
        if (policy.attached.get(name.casefold()) == version or policy.selected.get(name.casefold()) == version
                or _identity(lib) in policy.translations):
            raise ValueError("Another registered project still references this version.")
    target.unlink()
