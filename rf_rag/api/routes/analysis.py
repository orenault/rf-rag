"""Read-only analysis endpoints; the existing name-only context stays unchanged."""
from fastapi import APIRouter, HTTPException, Query

from rf_rag.analysis.workspace import workspace
from rf_rag.analysis.insights import statistics
from rf_rag.analysis.doctor import diagnose
from rf_rag.analysis.catalog import load
from rf_rag.config.settings import Settings
from rf_rag.core.keyword_names import keyword_key

router = APIRouter(tags=["analysis"])


def graph_for(root, versions=None):
    try:
        return workspace(root, Settings(), versions=versions, plugins=True)
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/catalogs")
def catalogs():
    try:
        return [c.summary() for c in load(Settings().catalog_dir)]
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/analysis/stats")
def project_statistics(root: str = "."):
    return statistics(graph_for(root))


@router.get("/analysis/graph")
def graph(root: str = "."):
    return graph_for(root).summary()


@router.get("/context/full")
def context(root: str = ".", name: str | None = None, source: str | None = None,
            id: str | None = None, version: str | None = None):
    if not id and not (name and name.strip()):
        raise HTTPException(422, "Provide a definition id or name.")
    data = graph_for(root)
    matches = [n for n in data.nodes.values()
               if (not id or n["id"] == id)
               and (not name or keyword_key(name) in {keyword_key(n["name"]),
                    *(keyword_key(t["name"]) for t in n["translations"])})
               and (not source or n["source"] == source.replace("\\", "/"))
               and (not version or n["version"] == version)]
    if not matches:
        raise HTTPException(404, "Definition not found.")
    if len(matches) > 1:
        raise HTTPException(409, {"message": "Select a definition by id.", "candidates": matches})
    return data.context(matches[0]["id"])


@router.get("/analysis/impact")
def impact(library: str, old: str, new: str, root: str = "."):
    data = graph_for(root, {library: old})
    try:
        return data.impact(library, old, new)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/analysis/similar")
def similar(id: str, root: str = ".", limit: int = Query(10, ge=1, le=50)):
    data = graph_for(root)
    if id not in data.nodes:
        raise HTTPException(404, "Definition not found.")
    return data.similar(id, limit)


@router.get("/doctor")
def doctor(root: str = "."):
    return {"checks": diagnose(Settings(), root)}
