"""Workspace analysis and explicit, versioned library imports."""
import os
from typing import Literal
from secrets import compare_digest

from pydantic import BaseModel, ConfigDict, Field
from rf_rag import import_library, open_knowledge
from rf_rag.index.url_source import DownloadError
from fastapi import APIRouter, HTTPException, Query, Request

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


class LibraryImport(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=160)
    version: str = Field(min_length=1, max_length=80)
    root: str = Field(default=".", min_length=1)
    package: str = Field(default="", max_length=160)
    rf_version: str | None = Field(default=None, max_length=80)
    trusted: bool = Field(default=False, strict=True)
    libraries: list[str] | None = Field(default=None, min_length=1, max_length=32)


@router.post("/catalogs/import")
def acquire_library(body: LibraryImport, request: Request):
    """Passive imports by default. Executable generation is a separate, local capability."""
    if body.trusted:
        secret = os.environ.get("RF_RAG_LIBDOC_TOKEN", "")
        supplied = request.headers.get("X-RF-RAG-Libdoc-Token", "")
        if (len(secret) < 32 or not request.client or request.client.host not in ("127.0.0.1", "::1")
                or not compare_digest(secret.encode(), supplied.encode())):
            raise HTTPException(403, "Trusted generation is not enabled for this client.")
    try:
        return import_library(**body.model_dump())
    except DownloadError as exc:
        raise HTTPException(502, str(exc)) from exc
    except (ValueError, OSError, RuntimeError, RecursionError) as exc:
        raise HTTPException(422, str(exc)[:240]) from exc


@router.get("/catalogs")
def catalogs():
    try:
        return [c.summary() for c in load(Settings().catalog_dir)]
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/analysis/libraries")
def libraries(root: str = "."):
    from rf_rag.analysis.profiles import profile_list
    graph = graph_for(root)
    return dict(dependencies=graph.dependencies, profiles=profile_list(),
                catalogs=[c.summary() for c in graph.catalogs],
                versions=[graph.catalog_info(c) for c in graph.catalog_versions])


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
    nodes = data.suites.values() if id in data.suites else data.nodes.values()
    if version or id in data.archived:
        nodes = (*nodes, *data.archived.values())
    matches = [n for n in nodes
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


def _knowledge(root):
    try:
        return open_knowledge(root)
    except (ValueError, OSError, RecursionError) as exc:
        raise HTTPException(422, str(exc)[:240]) from exc


@router.get("/knowledge/stats")
def knowledge_stats(root: str = "."):
    return _knowledge(root).statistics()


@router.get("/knowledge/search")
def knowledge_search(root: str = ".", q: str = Query("", max_length=512),
                     kind: Literal["keyword", "library", "local", "testcase", "suite", "guide"] = "keyword",
                     library: str = "", version: str = "", offset: int = Query(0, ge=0),
                     limit: int = Query(10, ge=1, le=30)):
    return _knowledge(root).evidence(q, kind=kind, library=library, version=version,
                                     offset=offset, limit=limit)


@router.get("/knowledge/context/{ident}")
def knowledge_context(ident: str, root: str = "."):
    explorer = _knowledge(root)
    if not explorer.graph.definition(ident):
        raise HTTPException(404, "Unknown definition.")
    return explorer.context(ident)
