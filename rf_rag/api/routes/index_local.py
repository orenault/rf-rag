from collections.abc import Iterator
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from rf_rag.config.settings import Settings
from rf_rag.index.documents import build_keyword_documents, build_testcase_documents
from rf_rag.index.metadata import WorkspaceMetadata
from rf_rag.index.metadata_builder import load_workspace_files
from rf_rag.plugins.registry import PluginError


router = APIRouter(prefix="/index/local", tags=["index"])


class IndexRequest(BaseModel):
    root: str = "."


def index_events(root: Path, *, require_content: bool = False) -> Iterator[dict]:
    """Use one pipeline for local folders and imported URL workspaces."""
    if not root.is_dir():
        raise HTTPException(400, "Workspace root must be a directory.")
    meta = WorkspaceMetadata(root=root)
    yield {"phase": "scan"}
    try:
        for current, total in load_workspace_files(meta):
            if current == total or current % max(1, total // 100) == 0:
                yield {"phase": "files", "current": current, "total": total}
    except PluginError as exc:
        raise HTTPException(503, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(400, "Cannot read workspace files.") from exc

    keywords = build_keyword_documents(meta)
    tests = build_testcase_documents(meta)
    if require_content and not (keywords or tests):
        raise HTTPException(422, "No keywords or test cases were found.")
    settings = Settings()
    from rf_rag.analysis.catalog import load
    from rf_rag.analysis.libraries import read_policy, bind
    from rf_rag.analysis.environment import inspect_target
    try:
        graph = bind(meta, load(settings.catalog_dir), settings.library_versions,
                     policy=read_policy(settings.catalog_dir, meta.root), managed=True,
                     target=inspect_target(settings.target_python))
        catalogs, dependencies = graph.catalogs, graph.dependencies
    except (OSError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc

    if settings.SEARCH_ENABLED:
        from rf_rag.rag.search import index_workspace

        yield {"phase": "vectors"}
        try:
            index_workspace(settings, meta.root, keywords, tests)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    yield {"result": {
        "root": str(meta.root),
        "keywords": [
            {"name": kw.name, "kind": kw.kind, "parent": kw.parent} for kw in meta.keywords
        ],
        "testcases": [{"name": tc.name, "suite": tc.suite} for tc in meta.tests],
        "keywords_indexed": len(keywords),
        "dependencies": dependencies,
        "catalog_keywords": sum(len(lib.keywords) for lib in catalogs),
        "testcases_indexed": len(tests),
        "suites_found": len(meta.robot_suites),
        "resources_found": len(meta.resource_files),
        "python_libraries_found": len(meta.python_libraries),
    }}


def index_response(events: Iterator[dict], progress: bool):
    if not progress:
        for event in events:
            if "result" in event:
                return event["result"]
        raise HTTPException(500, "Indexing ended without a result.")

    def stream():
        try:
            for event in events:
                yield json.dumps(event) + "\n"
        except HTTPException as exc:
            # Headers have already been sent; preserve the error in the final event.
            yield json.dumps({"status": exc.status_code, "error": exc.detail}) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@router.post("", summary="Index a local workspace", response_model=None)
def index_local(req: IndexRequest, progress: bool = False):
    if not req.root.strip():
        raise HTTPException(400, "Workspace root must be a directory.")
    return index_response(index_events(Path(req.root).resolve()), progress)
