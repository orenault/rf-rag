from __future__ import annotations

from fastapi import APIRouter, Query

from rf_rag.config.settings import Settings

router = APIRouter()


@router.get("/search")
def search(
    q: str = Query(..., description="Search query"),
    limit: int = Query(5, ge=1, le=50),
    doc_type: str | None = Query(None, description="Filter by document type"),
):
    """
    Read-only semantic search over indexed documents.

    v0.4.0 rules:
    - SEARCH_ENABLED = False  → dummy behavior (no Chroma, no embeddings)
    - SEARCH_ENABLED = True   → real vector search (controlled)
    """

    settings = Settings()

    # ------------------------------------------------------------------
    # 🔒 OFFLINE BY DEFAULT
    # ------------------------------------------------------------------
    if not settings.SEARCH_ENABLED:
        return {
            "query": q,
            "limit": limit,
            "filters": {"type": doc_type} if doc_type else {},
            "results": [],
        }

    # ------------------------------------------------------------------
    # 🚀 Real vector search (explicitly enabled)
    # ------------------------------------------------------------------
    from rf_rag.rag.chroma_client import get_chroma_client

    client = get_chroma_client()
    collection = client.get_or_create_collection(name="rf-rag")

    where = {"type": doc_type} if doc_type else None

    results = collection.query(
        query_texts=[q],
        n_results=limit,
        where=where,
    )

    ids = results.get("ids", [[]])[0]
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    hits = []
    for i in range(len(ids)):
        hits.append(
            {
                "id": ids[i],
                "content": docs[i],
                "score": distances[i] if distances else None,
                "metadata": metas[i] if metas else None,
            }
        )

    return {
        "query": q,
        "limit": limit,
        "filters": {"type": doc_type} if doc_type else {},
        "results": hits,
    }
