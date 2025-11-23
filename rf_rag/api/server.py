from fastapi import FastAPI
from rf_rag.config.settings import settings

app = FastAPI(
    title=settings.app_name,
    description=settings.description,
    version=settings.version,
    debug=settings.debug,
)


@app.get("/ping")
def ping() -> dict:
    """
    Health-check endpoint.
    """
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
    }
