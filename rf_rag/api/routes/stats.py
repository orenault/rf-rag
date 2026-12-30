from collections import Counter

from fastapi import APIRouter

from rf_rag.config.settings import Settings
from rf_rag.standard_libs.registry import STANDARD_LIBRARIES


router = APIRouter()


@router.get("/stats")
def get_stats(index: bool = False):
    """Report the catalogue separately from the optional live vector count."""
    stats = {
        "standard_libraries": {
            "count": len(STANDARD_LIBRARIES),
            "categories": dict(Counter(lib.category for lib in STANDARD_LIBRARIES)),
        }
    }
    if index:
        enabled = Settings().SEARCH_ENABLED
        count = 0
        if enabled:
            from chromadb.errors import NotFoundError

            from rf_rag.rag.search import COLLECTION_NAME, get_chroma_client

            try:
                collection = get_chroma_client().get_collection(
                    name=COLLECTION_NAME, embedding_function=None,
                )
                count = collection.count()
            except NotFoundError:
                pass
        stats["index"] = {"enabled": enabled, "documents": count}
    return stats
