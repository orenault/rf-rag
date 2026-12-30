from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from rf_rag.index.metadata_builder import build_workspace_metadata

router = APIRouter(prefix="/context/keyword", tags=["context"])


@router.get("")
def context_keyword(
    name: str = Query(..., min_length=1),
    root: str = Query(".", description="Workspace directory on the RF-RAG server"),
):
    """Return direct calls for a keyword in the requested workspace."""
    if not name.strip():
        raise HTTPException(status_code=422, detail="A keyword name is required.")
    workspace = Path(root).resolve()
    if not workspace.is_dir():
        raise HTTPException(status_code=400, detail="Workspace root must be a directory.")
    metadata = build_workspace_metadata(workspace)
    return {
        "keyword": name,
        "calls": metadata.dependency_graph.get_dependencies(name),
    }
