"""Read-only checks. Do not initialize Chroma, execute plugins or download models."""
from importlib.metadata import entry_points, PackageNotFoundError, version
import platform
import shutil

from rf_rag.config.toml import config_path
from rf_rag.analysis.workspace import workspace


def diagnose(config, root=".", *, graph=None, demo=False, label=None):
    checks = []

    def add(check, status, detail, **extra):
        checks.append(dict(check=check, status=status, detail=str(detail), **extra))

    add("Python", "ok", platform.python_version())
    add("RF-RAG", "ok", config.version)
    add("TOML", "ok", config_path() if config_path().is_file() else "defaults")
    for package in ("chromadb", "fastapi", "uvicorn", "robotframework"):
        try:
            add(package, "ok", version(package))
        except PackageNotFoundError:
            add(package, "optional" if package == "robotframework" else "error", "not installed")
    if config.enabled_plugins:
        available = [p.name for p in entry_points(group="rf_rag.plugins")]
        for name in config.enabled_plugins:
            add("plugin", "ok" if available.count(name) == 1 else "error", name)
    for label, directory in (("Chroma", config.chroma_persist_dir), ("URL cache", config.url_cache_dir),
                             ("catalog", None if demo else config.catalog_dir)):
        if not directory:
            add(label, "optional", "in-memory" if label == "Chroma" else "demo")
            continue
        path = directory.expanduser().resolve()
        parent = next((p for p in (path, *path.parents) if p.exists()), path)
        if not parent.is_dir():
            add(label, "error", path)
        else:
            add(label, "ok", f"{path} · {shutil.disk_usage(parent).free // 2**20} MiB free")
    if config.SEARCH_ENABLED:
        model = config.embeddings_model.expanduser()
        required = ("model.onnx", "tokenizer.json") if config.embeddings_provider == "onnx" else (
            "config.json", "modules.json")
        missing = [file for file in required if not (model / file).is_file()]
        if config.embeddings_provider == "sentence":
            try:
                version("sentence-transformers")
            except PackageNotFoundError:
                missing.append("sentence-transformers")
        add("embeddings", "error" if missing else "ok",
            f"{model} · missing: {', '.join(missing)}" if missing else model)
    else:
        add("embeddings", "optional", "disabled")
    try:
        if graph is None:
            graph = workspace(root, config, demo=demo)
        tests = sum(n["kind"] == "testcase" for n in graph.nodes.values())
        local = len(graph.steps)
        add("workspace", "ok" if local else "warning", label or graph.root)
        summary = f"{local - tests} KW · {tests} tests · {len(graph.bdd_tests)} RF BDD"
        if graph.scenarios:
            summary += f" · {len(graph.scenarios)} .feature"
        add("definitions", "ok", summary)
        add("snapshots", "ok" if graph.catalogs else "optional", len(graph.catalogs))
        if config.target_python and not demo:
            target = graph.target
            add("target_venv", "ok" if target.complete else "warning",
                target.label or "No verified target venv.",
                hint="Use the Python executable from the test venv, not the server's environment.")
            for dep in graph.dependencies:
                info = dep.get("availability", {})
                if dep.get("sites") and info.get("installation") in {"different_version", "not_installed"}:
                    add("target_dependency", "warning", f"{dep['name']} · {info['installation']}",
                        hint="Check the target environment against the selected catalog and the project pins.")
        for name, pin in graph.versions.items():
            if not any(lib.version == pin for lib in graph.libraries.get(name, [])):
                add("missing_version", "error", f"{name} {pin}")
        hints = {
            "missing_library": "Import the library's Libdoc JSON or check its Python path.",
            "missing_resource": "Check the resource path relative to the importing file.",
            "missing_translation": "Provide the translation bundle for this library version.",
            "version_required": "Pin the intended version in [catalog].versions.",
            "missing_version": "Import the pinned version or correct the version pin.",
            "ambiguous": "Qualify the call with the library alias or resource name.",
            "dynamic": "Check the variable at runtime.",
            "unresolved": "Check the keyword name and imports in the caller's scope.",
        }
        for issue in graph.issues:
            add(issue["status"], "warning", f"{issue['source']}:{issue['line']} · {issue['name']}",
                hint=hints.get(issue["status"], ""))
        counts = {}
        for lines in graph.edges.values():
            for e in lines:
                kind = e["status"]
                counts[kind] = counts.get(kind, 0) + 1
                if kind != "resolved":
                    caller = graph.nodes[e["caller"]]
                    add(kind, "warning", f"{caller['source']}:{e['line']} · {e['name']}",
                        caller=e["caller"], candidates=e["candidates"], hint=hints[kind])
        if counts.get("resolved"):
            add("resolved", "ok", counts["resolved"])
    except (ValueError, OSError, RuntimeError) as exc:
        add("workspace", "error", str(exc))
    return checks
