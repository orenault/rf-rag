from __future__ import annotations

from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from rf_rag.config.settings import Settings
from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.documents import (
    KeywordDocument,
    TestCaseDocument,
    build_keyword_documents,
    build_testcase_documents,
)


router = APIRouter(prefix="/index/local", tags=["index"])


# ------------------------------
# Pydantic model for input body
# ------------------------------
class IndexRequest(BaseModel):
    root: Optional[str] = "."


# ------------------------------
# Endpoint: index the workspace
# ------------------------------
@router.post("", summary="Indexer le workspace local", response_model=None)
def index_local(req: IndexRequest):
    """
    Indexe un workspace local :
    - parse les fichiers Robot Framework et libs Python
    - génère les métadonnées
    - génère les documents RAG (keywords + testcases)
    """
    root_path = Path(req.root).resolve()
    meta = build_workspace_metadata(root_path)

    # Build RAG documents
    keyword_docs: List[KeywordDocument] = build_keyword_documents(meta)
    testcase_docs: List[TestCaseDocument] = build_testcase_documents(meta)

    settings = Settings()
    if settings.SEARCH_ENABLED:
        from rf_rag.rag.search import index_workspace

        try:
            index_workspace(settings, meta.root, keyword_docs, testcase_docs)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "root": str(meta.root),
        "keywords": [
            {
                "name": kw.name,
                "kind": kw.kind,
                "parent": kw.parent,
            }
            for kw in meta.keywords  # <== Utilise meta.keywords (KeywordMeta) au lieu de keyword_docs
        ],
        "testcases": [
            {
                "name": tc.name,
                "suite": tc.suite,
            }
            for tc in meta.tests  # <== Utilise meta.tests (TestCaseMeta) au lieu de testcase_docs
        ],
        "keywords_indexed": len(keyword_docs),
        "testcases_indexed": len(testcase_docs),
        "suites_found": len(meta.robot_suites),
        "resources_found": len(meta.resource_files),
        "python_libraries_found": len(meta.python_libraries),
    }
