from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Literal


KeywordKind = Literal["robot", "resource", "python"]


@dataclass
class KeywordMeta:
    """
    Minimal metadata about a keyword, whatever its origin.

    kind:
        - "robot"    -> keyword defined in a .robot test suite
        - "resource" -> keyword defined in a .resource file
        - "python"   -> keyword defined in a Python library

    parent:
        - suite name (.robot)
        - resource file name (.resource)
        - python library name (class name)

    source:
        Path to the file where the keyword is defined.
    """

    name: str
    kind: KeywordKind
    parent: str
    source: Path
    lineno: Optional[int] = None
    documentation: Optional[str] = None


@dataclass
class TestCaseMeta:
    name: str
    suite: str
    source: Path
    lineno: Optional[int] = None
    documentation: Optional[str] = None


@dataclass
class WorkspaceMetadata:
    root: Path

    robot_suites: List = field(default_factory=list)
    resource_files: List = field(default_factory=list)
    python_libraries: List = field(default_factory=list)

    keywords: List[KeywordMeta] = field(default_factory=list)
    tests: List[TestCaseMeta] = field(default_factory=list)

    def add_keyword(self, kw: KeywordMeta) -> None:
        self.keywords.append(kw)

    def add_testcase(self, tc: TestCaseMeta) -> None:
        self.tests.append(tc)

    # Alias de compatibilité : certains endroits utilisent encore `testcases`
    @property
    def testcases(self) -> List[TestCaseMeta]:
        return self.tests
