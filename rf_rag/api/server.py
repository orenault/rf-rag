from __future__ import annotations

import uvicorn
from fastapi import FastAPI, HTTPException

from rf_rag.config.settings import Settings
from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.documents import (
    build_keyword_documents,
    build_testcase_documents,
)

# Import des routers API (à créer / compléter)
from rf_rag.api.routes.ping import router as ping_router
from rf_rag.api.routes.keywords import router as keywords_router
from rf_rag.api.routes.libraries import router as libraries_router
from rf_rag.api.routes.routes_tests import router as tests_router
from rf_rag.api.routes.index_local import router as index_local_router


# --------------------------------------------------------------------------------------
# FastAPI APP
# --------------------------------------------------------------------------------------

def create_app() -> FastAPI:
    """
    Factory principale pour créer l'application FastAPI.
    Toutes les routes et toute la configuration passent par ici.
    """
    settings = Settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=settings.description
    )

    # ---------------------------------------------
    # Mount API routes (keywords, libraries, tests)
    # ---------------------------------------------
    app.include_router(keywords_router)
    app.include_router(libraries_router)
    app.include_router(tests_router)
    app.include_router(index_local_router)  # <== RETIRÉ le préfixe (déjà dans le router)
    app.include_router(ping_router)
    return app


app = create_app()


# --------------------------------------------------------------------------------------
# Local execution (uv run python api/server.py)
# --------------------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "rf_rag.api.server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
