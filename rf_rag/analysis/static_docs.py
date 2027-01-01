"""Conservative Python source hints. Never import, extract or execute a distribution."""
import ast
from io import BytesIO
import tarfile
from zipfile import ZipFile
from zlib import error as ZlibError
from pathlib import PurePosixPath
from importlib.metadata import PathDistribution
from hashlib import sha256

from rf_rag.discovery.python_libs import _extract_keywords
from rf_rag.index.url_workspace import _safe_path
from .catalog import Catalog, Entry
from .profiles import _package

DYNAMIC = {"get_keyword_names", "run_keyword", "get_keyword_arguments",
           "get_keyword_documentation", "__getattr__"}
LIMIT = 2 * 1024 * 1024


def _find_module(modules, name):
    """Resolve an exact import and simple, local class re-exports only."""
    parts = name.split(".")
    for end in range(len(parts), 0, -1):
        path = "/".join(parts[:end])
        key = next((p for p in (path + "/__init__.py", path + ".py") if p in modules), None)
        if key is None:
            continue
        tree = ast.parse(modules[key])
        target = parts[-1]
        for _ in range(5):
            classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == target]
            if len(classes) == 1:
                return tree, classes[0], key
            if len(classes) > 1:
                return None
            imports = [(n, a) for n in tree.body if isinstance(n, ast.ImportFrom)
                       for a in n.names if (a.asname or a.name) == target]
            if not imports:
                return (tree, tree, key) if end == len(parts) else None
            if len(imports) != 1:
                return None
            node, alias = imports[0]
            base = key.split("/")[:-1]
            if node.level > len(base):
                return None
            prefix = base[:len(base) + 1 - node.level] if node.level else []
            module = "/".join([*prefix, *(node.module or "").split(".")]).strip("/")
            target = alias.name
            key = next((p for p in (module + ".py", module + "/__init__.py") if p in modules), None)
            if not key:
                return None
            tree = ast.parse(modules[key])
        return None
    return None


def from_modules(modules, name, package, version, digest, *, source="PyPI"):
    try:
        match = _find_module(modules, name)
        if not match:
            return None
        tree, obj, key = match
        if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in DYNAMIC
               for n in obj.body):
            return None
        if any(isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
               and n.value.value is False and any(isinstance(t, ast.Name) and t.id == "ROBOT_AUTO_KEYWORDS"
                                                  for t in n.targets) for n in obj.body):
            return None
        for scope in (tree, obj):
            for node in scope.body:
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and any(
                        isinstance(t, ast.Name) and t.id in {"ROBOT_LIBRARY_VERSION", "__version__"}
                        for t in node.targets):
                    if str(node.value.value) != version:
                        return None
        rows = []
        for kw in _extract_keywords(obj):
            if kw.name in {"__init__", "get_keyword_names"}:
                continue
            label = kw.name.replace("_", " ").title() if "_" in kw.name or kw.name.islower() else kw.name
            rows.append(Entry(name=label, method=kw.name, args=kw.arguments, doc=kw.documentation or ""))
        if not rows:
            return None
        return Catalog(name=name, package=package, version=version, keywords=rows, digest=digest,
                       origin="static", source=f"{source}: {package} {version} · {key} (AST)")
    except (SyntaxError, ValueError, UnicodeError, RecursionError, OverflowError):
        return None


def _modules(entries, name, *, source=False):
    """Bound the selected subtree and do not follow links or unpack source archives."""
    modules, size = {}, 0
    top = name.partition(".")[0]
    for path, length, reader in entries:
        parts = path.parts
        if source:
            parts = parts[1:] if parts else ()
            if parts and parts[0] == "src":
                parts = parts[1:]
        if not parts or parts[0] not in {top, top + ".py"} or path.suffix != ".py":
            continue
        _safe_path(str(path))
        key = "/".join(parts)
        size += length
        if size > LIMIT or len(modules) >= 300 or key in modules:
            return {}
        modules[key] = reader()
    return modules


def from_wheel(wheel, name, package, version, digest):
    """Read only the requested package subtree, with strict decompression limits."""
    entries = ((PurePosixPath(m.orig_filename), m.file_size, lambda: wheel.read(m))
               for m in wheel.infolist() if not m.is_dir())
    return from_modules(_modules(entries, name), name, package, version, digest)


def from_sdist(raw, name, package, version, digest, *, zipped):
    """Support release archives without a wheel. setup.py and build hooks are never run."""
    try:
        if zipped:
            with ZipFile(BytesIO(raw)) as archive:
                members = archive.infolist()
                if len(members) > 10000 or sum(m.file_size for m in members) > 32 * 1024 * 1024:
                    raise ValueError("Oversized source archive.")
                entries = ((PurePosixPath(m.orig_filename), m.file_size, lambda: archive.read(m))
                           for m in members if not m.is_dir())
                modules = _modules(entries, name, source=True)
        else:
            with tarfile.open(fileobj=BytesIO(raw), mode="r|gz") as archive:
                def entries():
                    for i, member in enumerate(archive):
                        if i >= 10000 or member.offset_data + member.size > 32 * 1024 * 1024:
                            raise ValueError("Oversized source archive.")
                        if member.isfile():
                            yield PurePosixPath(member.name), member.size, lambda: archive.extractfile(member).read()
                modules = _modules(entries(), name, source=True)
    except (OSError, EOFError, tarfile.TarError, ZlibError) as exc:
        raise ValueError("Cannot read the source archive.") from exc
    return from_modules(modules, name, package, version, digest)


def from_target(target, name, package, version):
    """Read only .py files owned by an exact installed distribution; never process .pth."""
    if not target.site or target.version(package) != version:
        return None
    site = target.site.resolve()
    try:
        for folder in site.glob("*.dist-info"):
            dist = PathDistribution(folder)
            if _package(dist.metadata.get("Name", "")) != package or dist.version != version:
                continue
            def entries():
                for path in dist.files or ():
                    if path.suffix != ".py" or path.parts[0] not in {name.split(".")[0], name + ".py"}:
                        continue
                    file = site.joinpath(*path.parts)
                    if file.resolve() != file or not file.is_file():
                        continue
                    yield PurePosixPath(path), file.stat().st_size, file.read_bytes
            modules = _modules(entries(), name)
            digest = sha256()
            for key, raw in sorted(modules.items()):
                digest.update(key.encode() + b"\0" + sha256(raw).digest())
            return from_modules(modules, name, package, version, digest.hexdigest(), source="venv")
    except (OSError, ValueError, UnicodeError, RuntimeError):
        return None
    return None
