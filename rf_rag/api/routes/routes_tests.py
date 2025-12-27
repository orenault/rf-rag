# rf_rag/api/routes/tests_routes.py

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Query

from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.metadata import WorkspaceMetadata, TestCaseMeta

router = APIRouter(prefix="/tests", tags=["tests"])


def _load_workspace(root: Path | None = None) -> WorkspaceMetadata:
    base = root or Path(".")
    return build_workspace_metadata(base)


def _matches_query(text: Optional[str], query: str) -> bool:
    if not query:
        return True
    if not text:
        return False
    return query.lower() in text.lower()


@router.get("", summary="Lister les cas de tests Robot Framework")
def list_testcases(
    root: Optional[str] = Query(
        None,
        description="Workspace root folder to scan.",
    ),
    query: str = Query(
        "",
        description="Filtre texte sur le nom et la documentation du test.",
    ),
    suite: Optional[str] = Query(
        None,
        description="Filtre sur le nom de suite (.robot).",
    ),
    limit: int = Query(
        50,
        ge=1,
        le=500,
        description="Nombre maximal d'éléments retournés.",
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Décalage pour la pagination.",
    ),
):
    """
    Endpoint de lecture seule pour interroger l'inventaire des cas de tests
    découverts dans les suites .robot.
    """
    workspace_root = Path(root) if root else None
    meta = _load_workspace(workspace_root)
    tests: List[TestCaseMeta] = list(meta.tests)  # <== CHANGÉ de testcases à tests

    if suite:
        tests = [tc for tc in tests if tc.suite == suite]

    if query:
        tests = [
            tc
            for tc in tests
            if _matches_query(tc.name, query)
            or _matches_query(tc.documentation, query)
        ]

    slice_ = tests[offset : offset + limit]

    return [
        {
            "name": tc.name,
            "suite": tc.suite,
            "path": str(tc.source),  # <== CHANGÉ de path à source
            "lineno": tc.lineno,
            "documentation": tc.documentation,
        }
        for tc in slice_
    ]
