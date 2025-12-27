# rf_rag/api/routes/libraries.py

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter

from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.metadata import WorkspaceMetadata, KeywordMeta
from rf_rag.discovery.python_libs import PythonLibrary

router = APIRouter(prefix="/libraries", tags=["libraries"])


def _load_workspace(root: Optional[Path] = None) -> WorkspaceMetadata:
    base = root or Path(".")
    return build_workspace_metadata(base)


@router.get("", summary="List detected Robot Framework Python libraries")
def list_libraries(root: Optional[str] = None):
    """
    Return the list of detected Robot Framework Python libraries,
    with their associated keywords.

    Query params:
        root: workspace root folder to scan.
    """
    workspace_root = Path(root) if root else None
    meta = _load_workspace(workspace_root)

    libs: List[PythonLibrary] = list(meta.python_libraries)
    keywords: List[KeywordMeta] = list(meta.keywords)

    # Index keywords by library name (KeywordMeta.parent holds the library/class name for python keywords)
    by_lib: Dict[str, List[KeywordMeta]] = {}
    for kw in keywords:
        if kw.kind == "python" and kw.parent:
            by_lib.setdefault(kw.parent, []).append(kw)

    result = []
    for lib in libs:
        lib_name = lib.library_name
        lib_kws = by_lib.get(lib_name, [])

        result.append(
            {
                "library": lib_name,
                "path": str(lib.path),
                "keywords": [
                    {
                        "name": kw.name,
                        "lineno": kw.lineno,
                        "documentation": kw.documentation,
                    }
                    for kw in sorted(lib_kws, key=lambda k: k.name.lower())
                ],
            }
        )

    # Stable ordering
    result.sort(key=lambda x: x["library"].lower())
    return result
