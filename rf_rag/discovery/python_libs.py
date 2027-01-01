"""
Discovery helpers for Robot Framework Python libraries.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List
import ast
from hashlib import sha256


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class PythonKeyword:
    """Representation of a Python keyword inside a Robot Framework library."""
    name: str
    lineno: int
    documentation: str | None = None
    arguments: list[str] = field(default_factory=list)


@dataclass
class PythonLibrary:
    """Representation of a Robot Framework Python library."""
    path: Path
    class_name: str
    library_name: str
    documentation: str | None
    keywords: List[PythonKeyword]
    digest: str = ""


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


def _decorator_name(deco):
    target = deco.func if isinstance(deco, ast.Call) else deco
    return getattr(target, "id", getattr(target, "attr", ""))


def _has_library_decorator(node: ast.ClassDef) -> bool:
    """Return True if class has @library decorator."""
    for deco in node.decorator_list:
        if _decorator_name(deco) == "library":
            return True
    return False


def _has_keyword_decorator(node: ast.FunctionDef) -> bool:
    """Return True if function has @keyword decorator."""
    for deco in node.decorator_list:
        if _decorator_name(deco) == "keyword":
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
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and _has_keyword_decorator(child):
            return True
    return False


def _extract_keywords(node):
    """Static signatures are hints; they do not capture dynamic keyword APIs."""
    kws = []
    explicit = any(isinstance(d, ast.Call) and _decorator_name(d) == "library" and
                   any(k.arg == "auto_keywords" and isinstance(k.value, ast.Constant)
                       and k.value.value is False for k in d.keywords)
                   for d in getattr(node, "decorator_list", []))
    for child in node.body:
        if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if child.name.startswith("_") or (explicit and not _has_keyword_decorator(child)):
            continue
        if any(_decorator_name(d) == "not_keyword" for d in child.decorator_list):
            continue
        name = child.name
        for deco in child.decorator_list:
            if isinstance(deco, ast.Call) and _decorator_name(deco) == "keyword":
                value = next((kw.value for kw in deco.keywords if kw.arg == "name"),
                             deco.args[0] if deco.args else None)
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    name = value.value
        args = child.args
        positional = [*args.posonlyargs, *args.args]
        defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
        signature = []
        for i, (arg, default) in enumerate(zip(positional, defaults)):
            if not (i == 0 and isinstance(node, ast.ClassDef) and arg.arg in {"self", "cls"}):
                signature.append(ast.unparse(arg) + ("=" + ast.unparse(default) if default else ""))
            if i + 1 == len(args.posonlyargs) and signature:
                signature.append("/")
        if args.vararg:
            signature.append("*" + ast.unparse(args.vararg))
        elif args.kwonlyargs:
            signature.append("*")
        for arg, default in zip(args.kwonlyargs, args.kw_defaults):
            signature.append(ast.unparse(arg) + ("=" + ast.unparse(default) if default else ""))
        if args.kwarg:
            signature.append("**" + ast.unparse(args.kwarg))
        kws.append(PythonKeyword(name, child.lineno, ast.get_docstring(child), signature))
    return kws


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def discover_python_libraries(python_files: Iterable[Path] | Path, *, imported=False) -> List[PythonLibrary]:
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

        digest = sha256(source.encode("utf-8")).hexdigest()
        before = len(libraries)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            
            # NOUVELLE LOGIQUE : détecte aussi les classes avec @keyword
            is_library = _is_library_class(node) or _has_keyword_methods(node)
            
            if not is_library and not (imported and node.name == path.stem):
                continue

            class_doc = ast.get_docstring(node)
            keywords = _extract_keywords(node)

            libraries.append(
                PythonLibrary(
                    path=path,
                    class_name=node.name,
                    library_name=node.name,
                    documentation=class_doc,
                    keywords=keywords,
                    digest=digest,
                )
            )

        if imported and len(libraries) == before:
            keywords = _extract_keywords(tree)
            if keywords:
                libraries.append(PythonLibrary(path, path.stem, path.stem, ast.get_docstring(tree), keywords, digest))

    return libraries
