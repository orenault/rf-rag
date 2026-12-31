from __future__ import annotations

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from rf_rag.config.settings import Settings, settings as default_settings
from rf_rag.plugins.registry import PluginError

# Import des routers API
from rf_rag.api.routes.ping import router as ping_router
from rf_rag.api.routes.keywords import router as keywords_router
from rf_rag.api.routes.libraries import router as libraries_router
from rf_rag.api.routes.routes_tests import router as tests_router
from rf_rag.api.routes.index_local import router as index_local_router
from rf_rag.api.routes.index_url import router as index_url_router
from rf_rag.api.routes.search import router as search_router
from rf_rag.api.routes.stats import router as stats_router
from rf_rag.api.routes.context_keyword import router as context_keyword_router
from rf_rag.api.routes.analysis import router as analysis_router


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
        description=settings.description,
    )

    @app.exception_handler(PluginError)
    async def plugin_error(request: Request, exc: PluginError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    app.include_router(keywords_router)
    app.include_router(libraries_router)
    app.include_router(tests_router)
    app.include_router(index_local_router)
    app.include_router(index_url_router)
    app.include_router(search_router)
    app.include_router(context_keyword_router)
    app.include_router(analysis_router)
    app.include_router(ping_router)
    app.include_router(stats_router)

    return app


app = create_app()


# --------------------------------------------------------------------------------------
# Local execution
# --------------------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "rf_rag.api.server:app",
        host=default_settings.api_host,
        port=default_settings.api_port,
        ws="none",
        reload=True,
    )
