from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from rf_rag.config.settings import Settings

router = APIRouter()


@router.get("/search")
def search(
    q: str = Query(..., description="Search query"),
    limit: int = Query(5, ge=1, le=50),
    doc_type: str | None = Query(None, description="Filter by document type"),
):
    """Search the in-memory index with explicit, locally computed embeddings."""
    settings = Settings()
    status, hits = "disabled", []
    if settings.SEARCH_ENABLED:
        from rf_rag.rag.search import search_documents

        try:
            status, hits = search_documents(settings, q, limit, doc_type)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "query": q,
        "limit": limit,
        "filters": {"type": doc_type} if doc_type else {},
        "status": status,
        "results": hits,
    }
