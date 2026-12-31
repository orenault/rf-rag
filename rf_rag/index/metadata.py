from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Literal

from rf_rag.parser.keyword_body import Call
from rf_rag.core.dependency_graph import DependencyGraph
from .dependency_graph_builder import build_dependency_graph


KeywordKind = Literal["robot", "resource", "python", "plugin"]


@dataclass
class KeywordMeta:
    """
    Minimal metadata about a keyword, whatever its origin.

    kind:
        - "robot"    -> keyword defined in a .robot test suite
        - "resource" -> keyword defined in a .resource file
        - "python"   -> keyword defined in a Python library
        - "plugin"   -> keyword contributed by an enabled workspace indexer

    parent:
        - suite name (.robot)
        - resource file name (.resource)
        - python library name (class name)
        - plugin name

    source:
        Path to the file where the keyword is defined.
    """

    name: str
    kind: KeywordKind
    parent: str
    source: Path
    lineno: Optional[int] = None
    documentation: Optional[str] = None
    calls: list[str] = field(default_factory=list)
    steps: list[Call] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)


@dataclass
class TestCaseMeta:
    name: str
    suite: str
    source: Path
    lineno: Optional[int] = None
    documentation: Optional[str] = None
    steps: list[Call] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)


@dataclass
class WorkspaceMetadata:
    root: Path

    robot_suites: List = field(default_factory=list)
    resource_files: List = field(default_factory=list)
    python_libraries: List = field(default_factory=list)

    keywords: List[KeywordMeta] = field(default_factory=list)
    tests: List[TestCaseMeta] = field(default_factory=list)

    @property
    def dependency_graph(self) -> DependencyGraph:
        """Build a graph from the current metadata without rescanning the workspace."""
        return build_dependency_graph(self)

    def add_keyword(self, kw: KeywordMeta) -> None:
        self.keywords.append(kw)

    def add_testcase(self, tc: TestCaseMeta) -> None:
        self.tests.append(tc)

    # Alias de compatibilité : certains endroits utilisent encore `testcases`
    @property
    def testcases(self) -> List[TestCaseMeta]:
        return self.tests
