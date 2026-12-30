from __future__ import annotations

from pathlib import Path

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
                documentation=getattr(tc, "documentation", None),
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
                calls=list(kw.calls),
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
                calls=list(kw.calls),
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


def build_workspace_metadata(root: Path | str) -> WorkspaceMetadata:
    """
    High-level builder that scans a workspace directory and aggregates metadata.

    Steps:
    - use scan_workspace to find .robot / .resource / .py
    - parse robot & resource files into structured models
    - discover python libraries & keywords
    - flatten everything into WorkspaceMetadata
    """
    root = Path(root).resolve()
    meta = WorkspaceMetadata(root=root)

    # 1) Walk files
    files = scan_workspace(root)
    robot_files = files.get("robot", [])
    resource_files = files.get("resource", [])
    python_files = files.get("python", [])

    # 2) Parse .robot suites
    for path in robot_files:
        suite = parse_robot_file(path)
        meta.robot_suites.append(suite)
        _build_from_robot_suite(suite, meta)

    # 3) Parse .resource files
    for path in resource_files:
        res = parse_resource_file(path)
        meta.resource_files.append(res)
        _build_from_resource_file(res, meta)

    # 4) Discover Python libraries
    libs = discover_python_libraries(python_files)
    meta.python_libraries.extend(libs)
    for lib in libs:
        _build_from_python_library(lib, meta)

    return meta
