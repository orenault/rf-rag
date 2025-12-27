"""
Discovery helpers for Robot Framework Python libraries.
"""

from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List
import ast


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class PythonKeyword:
    """Representation of a Python keyword inside a Robot Framework library."""
    name: str
    lineno: int
    documentation: str | None = None


@dataclass
class PythonLibrary:
    """Representation of a Robot Framework Python library."""
    path: Path
    class_name: str
    library_name: str
    documentation: str | None
    keywords: List[PythonKeyword]


# ---------------------------------------------------------------------------
# Internal AST helpers
# ---------------------------------------------------------------------------

def _is_library_base(base: ast.expr) -> bool:
    """True if base matches `Library` or `robot.api.deco.Library`."""
    if isinstance(base, ast.Name) and base.id == "Library":
        return True
    if isinstance(base, ast.Attribute) and base.attr == "Library":
        return True
    return False


def _has_library_decorator(node: ast.ClassDef) -> bool:
    """Return True if class has @library decorator."""
    for deco in node.decorator_list:
        if isinstance(deco, ast.Name) and deco.id == "library":
            return True
        if isinstance(deco, ast.Attribute) and deco.attr == "library":
            return True
    return False


def _has_keyword_decorator(node: ast.FunctionDef) -> bool:
    """Return True if function has @keyword decorator."""
    for deco in node.decorator_list:
        if isinstance(deco, ast.Name) and deco.id == "keyword":
            return True
        if isinstance(deco, ast.Attribute) and deco.attr == "keyword":
            return True
    return False


def _is_library_class(node: ast.ClassDef) -> bool:
    """Class is a RF library if decorated or inherits from Library."""
    if _has_library_decorator(node):
        return True
    for base in node.bases:
        if _is_library_base(base):
            return True
    return False


def _has_keyword_methods(node: ast.ClassDef) -> bool:
    """Return True if class has at least one @keyword decorated method."""
    for child in node.body:
        if isinstance(child, ast.FunctionDef) and _has_keyword_decorator(child):
            return True
    return False


def _extract_keywords_from_class(node: ast.ClassDef) -> List[PythonKeyword]:
    """Keyword = public function inside class."""
    kws: List[PythonKeyword] = []

    for child in node.body:
        if not isinstance(child, ast.FunctionDef):
            continue

        if child.name.startswith("_"):
            continue

        doc = ast.get_docstring(child)
        kws.append(PythonKeyword(name=child.name, lineno=child.lineno, documentation=doc))

    return kws


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def discover_python_libraries(python_files: Iterable[Path] | Path) -> List[PythonLibrary]:
    """
    Discover Python libraries in provided .py files or scan a folder.
    
    A class is considered a Robot Framework library if:
    - It has @library decorator, OR
    - It inherits from Library, OR
    - It has at least one method decorated with @keyword
    """
    # Case 1: user gives a directory
    if isinstance(python_files, Path) and python_files.is_dir():
        python_files = list(python_files.rglob("*.py"))

    libraries: List[PythonLibrary] = []

    for path in python_files:
        path = Path(path)
        if not path.is_file() or path.suffix.lower() != ".py":
            continue

        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            
            # NOUVELLE LOGIQUE : détecte aussi les classes avec @keyword
            is_library = _is_library_class(node) or _has_keyword_methods(node)
            
            if not is_library:
                continue

            class_doc = ast.get_docstring(node)
            keywords = _extract_keywords_from_class(node)

            libraries.append(
                PythonLibrary(
                    path=path,
                    class_name=node.name,
                    library_name=node.name,
                    documentation=class_doc,
                    keywords=keywords,
                )
            )

    return libraries
