from fastapi import APIRouter
from rf_rag.config.settings import settings

router = APIRouter(tags=["ping"])

@router.get("/ping")
def ping():
    """
    Simple health-check endpoint.

    Doit renvoyer :
    {
        "status": "ok",
        "version": "...",
        "name": "..."
    }
    """
    return {
        "status": "ok",
        "version": settings.version,
        "name": settings.app_name,
    }
