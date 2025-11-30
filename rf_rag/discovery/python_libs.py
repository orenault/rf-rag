"""
Discovery helpers for Robot Framework Python libraries.

Responsibilities (v0.2.0):
- Discover Python files that expose at least one Robot Framework library class
  (either inheriting from robot.api.deco.Library or decorated with @library).
- Detect candidate keywords inside those classes.

This is a *static* and relatively naive implementation:
- We never import user code.
- We rely on simple AST pattern matching.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Dict, Any

import ast


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class PythonKeyword:
    """Representation of a Python keyword inside a Robot Framework library."""

    name: str
    lineno: int


@dataclass
class PythonLibrary:
    """Representation of a Robot Framework Python library."""

    path: Path
    class_name: str
    library_name: str
    keywords: List[PythonKeyword]


# ---------------------------------------------------------------------------
# Internal AST helpers
# ---------------------------------------------------------------------------


def _is_library_base(base: ast.expr) -> bool:
    """
    Return True if the class base expression matches 'robot.api.deco.Library'
    or simply 'Library'.

    Matches patterns like:
        class MyLib(Library):
        class MyLib(robot.api.deco.Library):
    """
    # Library
    if isinstance(base, ast.Name) and base.id == "Library":
        return True

    # robot.api.deco.Library
    if isinstance(base, ast.Attribute) and base.attr == "Library":
        # We don't enforce the full qualified name, it's enough for v0.2.0
        return True

    return False


def _has_library_decorator(node: ast.ClassDef) -> bool:
    """
    Return True if the class has a @library decorator.

    We accept:
        @library
        @robot.api.deco.library
        @something.library
    """
    for deco in node.decorator_list:
        # @library
        if isinstance(deco, ast.Name) and deco.id == "library":
            return True

        # @x.y.library
        if isinstance(deco, ast.Attribute) and deco.attr == "library":
            return True

    return False


def _is_library_class(node: ast.ClassDef) -> bool:
    """
    Determine if an AST ClassDef is a Robot Framework library class.

    Criteria (v0.2.0):
    - has @library decorator
      OR
    - inherits from Library / robot.api.deco.Library
    """
    if _has_library_decorator(node):
        return True

    for base in node.bases:
        if _is_library_base(base):
            return True

    return False


def _extract_keywords_from_class(node: ast.ClassDef) -> List[PythonKeyword]:
    """
    Extract candidate keywords from a library class.

    Rules (v0.2.0, simple heuristic):
    - any function defined directly in the class body (ast.FunctionDef)
    - whose name:
        - does NOT start with "_" (ignore private / dunder)
        - and is not a magic method

    We DO NOT inspect decorators like @keyword yet — that will come later
    if we need more fine-grained control.
    """
    keywords: List[PythonKeyword] = []

    for child in node.body:
        if not isinstance(child, ast.FunctionDef):
            continue

        name = child.name

        # Ignore "private" or magic methods
        if name.startswith("_"):
            continue

        keywords.append(PythonKeyword(name=name, lineno=child.lineno))

    return keywords


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def discover_python_libraries(python_files: Iterable[Path]) -> List[PythonLibrary]:
    """
    Given a collection of .py files, return a list of PythonLibrary descriptors.

    Parameters
    ----------
    python_files : Iterable[Path]
        Typically the list produced by the file walker (category "python").

    Returns
    -------
    list[PythonLibrary]
    """
    libraries: List[PythonLibrary] = []

    for path in python_files:
        # Robustness: ignore non-files or non-.py paths quietly
        path = Path(path)
        if not path.is_file():
            continue
        if path.suffix.lower() != ".py":
            continue

        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            # If we can't read a file, we just skip it
            continue

        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            # Invalid Python: ignore for now
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue

            if not _is_library_class(node):
                continue

            keywords = _extract_keywords_from_class(node)

            lib = PythonLibrary(
                path=path,
                class_name=node.name,
                library_name=node.name,  # v0.2.0: class name == library name
                keywords=keywords,
            )
            libraries.append(lib)

    return libraries
