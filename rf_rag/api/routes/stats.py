from fastapi import APIRouter

router = APIRouter()


@router.get("/stats")
def get_stats():
    """Return basic RF-RAG statistics."""
    return {
        "standard_libraries": {
            "count": 11,
            "categories": {
                "core": 7,
                "external": 4,
            },
        }
    }
