from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from rf_rag.config.settings import Settings
from rf_rag.index.text_search import search_text

router = APIRouter()


@router.get("/search")
def search(
    q: str = Query(..., description="Search query"),
    limit: int | None = Query(None, ge=1, le=50, description="Override the server's result limit"),
    doc_type: str | None = Query(None, description="Filter by document type"),
    mode: Literal["semantic", "text"] = Query("semantic"),
    root: str | None = Query(None, description="Server workspace directory for text search"),
    include_catalog: bool = False,
    installed_only: bool = False,
):
    """Search the semantic index or read names and documentation from a workspace."""
    settings = Settings()
    limit = settings.search_top_k if limit is None else limit
    filters = {"type": doc_type} if doc_type else {}
    if installed_only and (not include_catalog or mode != "text"):
        raise HTTPException(422, "installed_only requires mode=text and include_catalog=true.")
    if mode == "text":
        if not q.strip():
            raise HTTPException(status_code=422, detail="A text query is required.")
        if doc_type not in (None, "keyword", "testcase"):
            raise HTTPException(status_code=422, detail="Expected keyword or testcase.")
        workspace = Path(root if root is not None else ".").resolve()
        if (root is not None and not root.strip()) or not workspace.is_dir():
            raise HTTPException(status_code=400, detail="Workspace root must be a directory.")
        filters["root"] = str(workspace)
        graph = None
        if include_catalog:
            from rf_rag.analysis.workspace import workspace as analyze_workspace
            try:
                graph = analyze_workspace(workspace, settings)
            except (OSError, ValueError) as exc:
                raise HTTPException(422, str(exc)) from exc
            filters["include_catalog"] = True
            if installed_only:
                filters["installed_only"] = True
        return {
            "query": q, "limit": limit, "filters": filters, "mode": "text", "status": "ready",
            "results": search_text(workspace, q.strip(), limit, doc_type, graph=graph, installed_only=installed_only),
        }
    if include_catalog:
        raise HTTPException(422, "The include_catalog parameter requires mode=text.")
    if root is not None:
        raise HTTPException(status_code=422, detail="The root parameter requires mode=text.")

    status, hits = "disabled", []
    if settings.SEARCH_ENABLED:
        from rf_rag.rag.search import search_documents

        if settings.search_max_distance is not None:
            filters["max_distance"] = settings.search_max_distance
        try:
            status, hits = search_documents(settings, q, limit, doc_type)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "query": q,
        "limit": limit,
        "filters": filters,
        "status": status,
        "results": hits,
    }
