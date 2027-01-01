"""Opt-in collector for trusted libraries, never invoked on project discovery."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .catalog import from_spec
from .profiles import PACKAGES, STANDARD, canonical, requirements
from rf_rag.index.metadata_builder import build_workspace_metadata

# Do not use a checkout or its PYTHONPATH as the interpreter's working directory.
INFO = """import json, robot, importlib.metadata as md
print(json.dumps([robot.__version__, {d.metadata['Name'].lower(): d.version
    for d in md.distributions() if d.metadata['Name']}]))"""
VERSION = r"[0-9][a-zA-Z0-9.!+_-]*"


def _run(args, cwd, timeout=60):
    # Do not forward application secrets (e.g. Xray credentials) into the collector.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "HOME", "USERPROFILE",
               "APPDATA", "LOCALAPPDATA", "TMP", "TEMP", "TMPDIR", "LANG", "LC_ALL",
               "SSL_CERT_FILE", "SSL_CERT_DIR"}
    if Path(args[0]).stem.lower() == "uv":
        allowed.update({"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "UV_CACHE_DIR",
                        "UV_OFFLINE", "UV_NATIVE_TLS", "UV_SYSTEM_CERTS"})
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    if Path(args[0]).is_absolute():
        env["PATH"] = str(Path(args[0]).parent) + os.pathsep + env.get("PATH", "")
    try:
        proc = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                              env=env, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"Timeout ({timeout}s)") from exc
    if proc.returncode:
        # Never persist arbitrary output from a library (possibly containing credentials).
        raise ValueError(f"Process failed (exit {proc.returncode}).")
    return proc.stdout


@contextmanager
def interpreter(python, rf_version, packages, *, wheels_only=False):
    """The version option builds a disposable venv, outside both the app and the project."""
    if packages and not rf_version:
        raise ValueError("Use --rf-version with --package.")
    if not rf_version:
        if not python or not python.is_file():
            raise ValueError("Choose the Python executable of a trusted RF environment with --python.")
        yield python.absolute()
        return
    if not re.fullmatch(VERSION, rf_version) or any(
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*==" + VERSION, item) for item in packages
    ):
        raise ValueError("Provide exact versions: --rf-version X.Y.Z --package NAME==X.Y.Z.")
    uv = shutil.which("uv")
    if not uv:
        raise ValueError("uv is required to create a disposable environment. Alternatively use --python.")
    with TemporaryDirectory(prefix="rf-rag-venv-") as tmp:
        venv = Path(tmp) / "env"
        cmd = [uv, "venv", "--no-config", str(venv)]
        if python:
            cmd.extend(["--python", str(python.absolute())])
        _run(cmd, tmp, 180)
        exe = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        args = [uv, "pip", "install", "--no-config", "--python", str(exe)]
        if wheels_only:
            args.extend(["--only-binary", ":all:"])
        _run([*args, f"robotframework=={rf_version}", *packages], tmp, 300)
        yield exe


def standard_names(python: Path):
    """Read the selected RF release's own list in the trusted collector, never in the service."""
    code = "import json, robot.libraries as libs; print(json.dumps(sorted(libs.STDLIBS)))"
    with TemporaryDirectory(prefix="rf-rag-stdlib-") as tmp:
        raw = _run([str(python.absolute()), "-I", "-c", code], tmp)
    names = json.loads(raw.splitlines()[-1])
    # Older releases list Reserved, which is not an exportable keyword library.
    # Never run names discovered in a package unless explicitly supported here.
    if not isinstance(names, list) or "BuiltIn" not in names or not all(isinstance(n, str) for n in names):
        raise ValueError("Cannot identify the standard libraries of this RF version.")
    return tuple(n for n in STANDARD if n != "Remote" and n in names)


def capture(python: Path, names, *, root=None, include_standard=False, package_map=None, local_version=None):
    """Return exact exports and an explicit list of incomplete or unsupported imports."""
    names = {canonical(name) for name in names}
    missing = []
    if root is not None:
        meta = build_workspace_metadata(root, plugins=False)
        for row in requirements(meta):
            name = row["name"]
            if row["kind"] in {"dynamic", "remote"}:
                missing.append(dict(name=name, reason=row["kind"]))
            elif row["kind"] == "local":
                # Only files resolved within the selected trusted root, never remote paths.
                from .graph import _path
                for site in row["sites"]:
                    local_name = name + ".py" if name.isidentifier() else name
                    file = _path(meta.root / site["source"], local_name, meta.root)
                    if file and file.is_file():
                        names.add(str(file))
            else:
                names.add(name)
    if include_standard:
        names.update(standard_names(python))
    if not names:
        raise ValueError("Choose --standard, --root, --profile or --library.")
    items = []
    with TemporaryDirectory(prefix="rf-rag-libdoc-") as tmp:
        prefix = [str(python.absolute()), "-I"]
        try:
            rf, versions = json.loads(_run([*prefix, "-c", INFO], tmp).splitlines()[-1])
        except (ValueError, IndexError, OSError) as exc:
            raise ValueError("Cannot read Robot Framework in the selected Python environment.") from exc
        for name in sorted(names):
            if name == "Remote":
                missing.append(dict(name=name, reason="remote"))
                continue
            if not (re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.]*", name)
                    or (Path(name).is_absolute() and Path(name).suffix.lower() == ".py")):
                missing.append(dict(name=name, reason="unsupported import"))
                continue
            try:
                # Do not retry a failing constructor. Use XML for pre-4 releases.
                legacy = int(rf.split(".")[0]) < 4
                file = Path(tmp) / ("library.xml" if legacy else "library.json")
                file.unlink(missing_ok=True)
                options = [] if legacy else ["-s", "RAW"]
                _run([*prefix, "-m", "robot.libdoc", *options, name, str(file)], tmp)
                from .profiles import _package
                package = PACKAGES.get(name) or (package_map or {}).get(name)
                fallback = rf if name in STANDARD else versions.get((package or "").lower())
                if package and not fallback:
                    fallback = next((v for k, v in versions.items() if _package(k) == _package(package)), None)
                if Path(name).is_absolute():
                    fallback = local_version
                if file.suffix == ".json":
                    declared = json.loads(file.read_text(encoding="utf-8-sig")).get("version")
                else:
                    from xml.etree import ElementTree
                    declared = ElementTree.parse(file).findtext("version")
                lib = from_spec(file, fallback if not declared else None)
                if name in STANDARD and lib.version != rf:
                    raise ValueError("Unexpected RF version.")
                if package and name not in STANDARD and fallback and lib.version != fallback:
                    raise ValueError("Package and library versions differ; check the exported Libdoc.")
                # Never retain host paths, timestamps or the original Python code.
                lib = lib.model_copy(update={"source": f"Libdoc: {lib.name} ({lib.version})",
                                             "digest": "", "package": package})
                if any(c.name.casefold() == lib.name.casefold() and c.version == lib.version for c in items):
                    raise ValueError("Duplicate library identity.")
                items.append(lib)
            except (OSError, ValueError, RuntimeError) as exc:
                missing.append(dict(name=Path(name).name, reason=str(exc)))
    if not items:
        raise ValueError("No usable library: " + json.dumps(missing, ensure_ascii=False))
    return dict(format="rf-rag/catalog-v1", robotframework=rf, libraries=items, missing=missing)
