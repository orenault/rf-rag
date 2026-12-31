from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from rf_rag.config.settings import Settings
from rf_rag.plugins.registry import PluginRegistry
from rf_rag.fs.file_walker import scan_workspace
from rf_rag.parser.robot_parser import parse_robot_file, RobotSuite
from rf_rag.parser.resource_parser import parse_resource_file, ResourceFile
from rf_rag.discovery.python_libs import discover_python_libraries, PythonLibrary

from .metadata import KeywordMeta, TestCaseMeta, WorkspaceMetadata


def _build_from_robot_suite(suite: RobotSuite, meta: WorkspaceMetadata) -> None:
    """Populate WorkspaceMetadata from a RobotSuite object."""

    # Test cases
    for tc in suite.test_cases:
        meta.add_testcase(
            TestCaseMeta(
                name=tc.name,
                suite=suite.name,
                source=suite.path,
                lineno=getattr(tc, "lineno", None),
                documentation=getattr(tc, "documentation", None), steps=list(tc.steps),
            )
        )

    # Keywords -> kind="robot"
    for kw in suite.keywords:
        meta.add_keyword(
            KeywordMeta(
                name=kw.name,
                kind="robot",
                parent=suite.name,
                source=suite.path,
                lineno=getattr(kw, "lineno", None),
                documentation=getattr(kw, "documentation", None),
                calls=list(kw.calls), steps=list(kw.steps), arguments=list(kw.arguments),
            )
        )


def _build_from_resource_file(res: ResourceFile, meta: WorkspaceMetadata) -> None:
    """Populate WorkspaceMetadata from a ResourceFile object."""

    parent = res.name if hasattr(res, "name") else res.path.stem

    for kw in res.keywords:
        meta.add_keyword(
            KeywordMeta(
                name=kw.name,
                kind="resource",
                parent=parent,
                source=res.path,
                lineno=getattr(kw, "lineno", None),
                documentation=getattr(kw, "documentation", None),
                calls=list(kw.calls), steps=list(kw.steps), arguments=list(kw.arguments),
            )
        )


def _build_from_python_library(lib: PythonLibrary, meta: WorkspaceMetadata) -> None:
    """Populate WorkspaceMetadata from a PythonLibrary object."""

    parent = lib.library_name

    for kw in lib.keywords:
        meta.add_keyword(
            KeywordMeta(
                name=kw.name,
                kind="python",
                parent=parent,
                source=lib.path,
                lineno=getattr(kw, "lineno", None),
                documentation=getattr(kw, "documentation", None),
            )
        )


def load_workspace_files(meta: WorkspaceMetadata, *, plugins: bool = True) -> Iterator[tuple[int, int]]:
    """Populate metadata one file at a time and report actual file counts."""
    files = scan_workspace(meta.root)
    groups = (
        (files.get("robot", []), lambda path: [parse_robot_file(path)], meta.robot_suites, _build_from_robot_suite),
        (files.get("resource", []), lambda path: [parse_resource_file(path)], meta.resource_files, _build_from_resource_file),
        (files.get("python", []), lambda path: discover_python_libraries([path]), meta.python_libraries, _build_from_python_library),
    )
    total = sum(len(paths) for paths, *_ in groups)
    processed = 0
    yield processed, total
    for paths, parse, items, add in groups:
        for path in paths:
            for item in parse(path):
                items.append(item)
                add(item, meta)
            processed += 1
            yield processed, total

    if not plugins:
        return
    registry = PluginRegistry.discover(Settings().enabled_plugins)
    for name, doc in registry.index(meta.root):
        if doc.type == "keyword":
            meta.add_keyword(KeywordMeta(
                name=doc.name, kind="plugin", parent=name, source=Path(doc.source),
                lineno=doc.lineno, documentation=doc.documentation, calls=list(doc.calls),
            ))
        else:
            meta.add_testcase(TestCaseMeta(
                name=doc.name, suite=name, source=Path(doc.source),
                lineno=doc.lineno, documentation=doc.documentation,
            ))


def build_workspace_metadata(root: Path | str, *, plugins: bool = True) -> WorkspaceMetadata:
    """Collect suites, resources and Python libraries without running their code."""
    meta = WorkspaceMetadata(root=Path(root).resolve())
    for _ in load_workspace_files(meta, plugins=plugins):
        pass
    return meta
