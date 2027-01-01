"""Opt-in snapshots of imported projects. Never persist executable source files."""
from dataclasses import asdict
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .catalog import Catalog, load
from .libraries import Policy, bind, read_policy, write_policy
from rf_rag.discovery.python_libs import PythonLibrary
from rf_rag.index.metadata import KeywordMeta, TestCaseMeta, WorkspaceMetadata
from rf_rag.parser.keyword_body import Call, Import
from rf_rag.parser.locales import language_codes
from rf_rag.parser.resource_parser import ResourceFile
from rf_rag.parser.robot_parser import RobotSuite


def project_file(directory, ident):
    if not re.fullmatch(r"[a-f0-9]{24}", ident):
        raise ValueError("Invalid project id.")
    return directory.expanduser() / "projects" / (ident + ".project.json")


def project_root(directory, ident):
    return project_file(directory, ident).with_suffix("").resolve()


def _relative(root, value):
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Invalid project path.")
    return path


def _safe_value(value):
    # Preserve the shape of the call and named argument keys, not live values.
    name, sep, _ = value.partition("=")
    return name + "=..." if sep and re.fullmatch(r"[a-zA-Z_][\w-]*", name) else "..."


def serialize(label, graph):
    meta = graph.metadata

    def files(items):
        return [dict(name=f.name, languages=f.languages, path=f.path.relative_to(meta.root).as_posix(), imports=[
            dict(kind=i.kind, line=i.line, name=i.name, args=[
                a if a.upper() in ("AS", "WITH NAME") or a.lower().startswith("language=")
                or (n and i.args[n - 1].upper() in ("AS", "WITH NAME")) else "..."
                for n, a in enumerate(i.args)]) for i in f.imports]) for f in items]

    def rows(items):
        result = []
        for obj in items:
            row = asdict(obj)
            row["source"] = obj.source.relative_to(meta.root).as_posix()
            for step in row["steps"]:
                step["args"] = [_safe_value(a) for a in step["args"]]
            result.append(row)
        return result

    return dict(format="rf-rag/project-v1", label=label, locked=graph.locked,
                suites=files(meta.robot_suites), resources=files(meta.resource_files),
                python=[dict(path=f.path.relative_to(meta.root).as_posix(), name=f.library_name, digest=f.digest)
                        for f in meta.python_libraries],
                keywords=rows(meta.keywords), tests=rows(meta.tests), scenarios=graph.scenarios,
                exports=[lib.model_dump() for lib in graph.exports])


def restore(directory, ident, payload, versions=None, target=None):
    if payload.get("format") != "rf-rag/project-v1":
        raise ValueError("Unsupported project file.")
    root = project_root(directory, ident)
    meta = WorkspaceMetadata(root)

    def files(key, cls):
        return [cls(_relative(root, row["path"]), row["name"],
                    languages=language_codes((), row.get("languages", [row.get("language", "en")])), imports=[
            Import(**{**i, "args": tuple(i["args"])}) for i in row["imports"]]) for row in payload[key]]

    def rows(key, cls):
        return [cls(**{**row, "source": _relative(root, row["source"]), "steps": [
            Call(**{**s, "args": tuple(s["args"])}) for s in row["steps"]]}) for row in payload[key]]

    meta.robot_suites = files("suites", RobotSuite)
    meta.resource_files = files("resources", ResourceFile)
    meta.python_libraries = [PythonLibrary(_relative(root, row["path"]), row["name"],
                                           row["name"], None, [], row.get("digest", "")) for row in payload["python"]]
    meta.keywords = rows("keywords", KeywordMeta)
    meta.tests = rows("tests", TestCaseMeta)
    policy = read_policy(directory, root) or Policy()
    graph = bind(meta, load(directory), versions, policy=policy, locked=payload["locked"], target=target,
                 exports=[Catalog.model_validate(c) for c in payload["exports"]])
    graph.scenarios = payload["scenarios"]
    return graph


def register(directory, ident, label, graph):
    target = project_file(directory, ident)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = serialize(label, graph)
    root = project_root(directory, ident)
    policy = graph.policy or Policy()
    policy = policy.model_copy(update={"attached": dict(graph.versions)})
    with NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(json.dumps(data, ensure_ascii=False).encode())
    try:
        if target.exists() or target.is_symlink():
            raise ValueError("Project already exists.")
        write_policy(directory, root, policy)
        try:
            temp.replace(target)
        except OSError:
            from .libraries import policy_file
            policy_file(directory, root).unlink(missing_ok=True)
            raise
    finally:
        temp.unlink(missing_ok=True)
    return restore(directory, ident, data, graph.requested, graph.target)


def saved_projects(directory, versions=None, target=None):
    for path in sorted((directory.expanduser() / "projects").glob("*.project.json")):
        ident = path.name.split(".")[0]
        if path.is_symlink() or path != project_file(directory, ident):
            raise ValueError("Unexpected project file.")
        payload = json.loads(path.read_text(encoding="utf-8"))
        yield ident, payload["label"], restore(directory, ident, payload, versions, target)


def forget(directory, ident):
    from .libraries import policy_file
    target = project_file(directory, ident)
    target.unlink()
    policy_file(directory, project_root(directory, ident)).unlink(missing_ok=True)
