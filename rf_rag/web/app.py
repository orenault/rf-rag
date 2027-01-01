"""Loopback-only explorer. Imports accept bytes or public HTTPS, never server paths."""
from functools import lru_cache
import gzip
from hmac import compare_digest
from secrets import token_urlsafe
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.background import BackgroundTask
from starlette.middleware.trustedhost import TrustedHostMiddleware

from rf_rag.analysis.doctor import diagnose
from rf_rag.analysis.graph import Graph
from rf_rag.analysis.graph_layout import graph_layouts
from rf_rag.analysis.knowledge import Knowledge
from rf_rag.analysis.guides import Guide, read_guides, save_guide
from rf_rag.analysis.insights import neighborhood, statistics
from rf_rag.analysis.workspace import workspace
from rf_rag.analysis.usages import UsageIndex
from rf_rag.cli.i18n import language_code
from rf_rag.index.url_source import MAX_DOWNLOAD, DownloadError
from rf_rag.web.sources import Confirm, Project, Projects, Source, LibraryAction, LibraryChoice, RepositoryError

STATIC = Path(__file__).parent / "static"
MAX_BODY = (MAX_DOWNLOAD * 4 // 3) + 1024 * 1024


@lru_cache(maxsize=1)
def _mermaid():
    # Keep the distribution byte-identical across LF and Windows CRLF checkouts.
    return gzip.decompress((STATIC.parent / "vendor" / "mermaid.min.js.gz").read_bytes())


def require_local_action(request):
    content_type = request.headers.get("content-type", "").split(";")[0]
    origin = request.headers.get("origin")
    if (request.headers.get("x-rf-rag") != "1" or content_type != "application/json"
            or origin != f"http://{request.headers.get('host')}"
            or urlsplit(origin).hostname not in {"127.0.0.1", "localhost"}):
        raise HTTPException(403, "Use the local RF-RAG interface.")


async def read_import(request, schema):
    require_local_action(request)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BODY:
            raise HTTPException(413, "Import exceeds 16 MiB.")
        raw.extend(chunk)
    try:
        return schema.model_validate_json(raw)
    except ValueError as exc:
        # Never echo a submitted file or a credential in an error.
        raise HTTPException(422, "Invalid import request.") from exc


def create_web(root, config, *, demo=False, stop=None, allow_libdoc=()):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    projects = Projects(workspace(root, config, demo=demo), config, demo, allow_libdoc if stop else ())

    # Only the standalone CLI owns a server. Embedded apps cannot stop their host.
    token = token_urlsafe(32) if stop is not None else None
    stopping = False
    imports = 0

    def get(project):
        try:
            return projects.get(project)
        except ValueError as exc:
            raise HTTPException(404, "Unknown project.") from exc

    @lru_cache(maxsize=1)
    def combined(rows):
        graph = Knowledge(rows)
        if not demo:
            graph.guides = read_guides(config.catalog_dir)
        return Project("all", graph, demo)

    def view(project):
        if project != "all":
            return get(project)
        return combined(tuple((key, item.label, item.graph) for key, item in projects.items.copy().items()))

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return PlainTextResponse("Forbidden", status_code=403)
        nonlocal imports
        importing = request.method == "POST" and request.url.path.startswith(("/api/import/", "/api/guides"))
        if importing and stopping:
            return PlainTextResponse("Stopping", status_code=409)
        imports += int(importing)
        try:
            response = await call_next(request)
        finally:
            imports -= int(importing)
        response.headers.update({
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; "
                                       "form-action 'none'; connect-src 'self'; img-src 'self' data:",
        })
        return response

    @app.get("/favicon.ico")
    def favicon():
        return Response(status_code=204)

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/assets/{name}")
    def asset(name: str):
        if name == "mermaid.min.js":
            return Response(_mermaid(), media_type="text/javascript")
        if name not in {"app.js", "style.css", "messages.json", "graph.js", "graph_layout.js", "sources.js", "directory.js", "libraries.js"}:
            raise HTTPException(404)
        return FileResponse(STATIC / name)

    if stop is not None:
        @app.post("/api/stop")
        async def shutdown(request: Request):
            nonlocal stopping
            require_local_action(request)
            if not compare_digest(request.headers.get("x-rf-rag-session", "").encode(), token.encode()):
                raise HTTPException(403, "Invalid web session.")
            if imports or stopping:
                raise HTTPException(409, "An import or shutdown is in progress.")
            stopping = True
            return Response(status_code=204, background=BackgroundTask(stop))

    @app.get("/api/workspace")
    def data(project: str = "base", compact: bool = False):
        current = view(project)
        summary = current.explorer.overview() if compact else current.graph.summary()
        if compact and token:
            summary["stop_token"] = token
        return {**summary, "root": current.label, "demo": current.demo,
                "language": language_code(), "version": config.version, "project": project,
                "projects": [{"id": key, "label": item.label, "demo": item.demo, "persisted": item.persisted or key == "base"}
                             for key, item in projects.items.copy().items()]}

    @app.post("/api/guides")
    async def guide(request: Request):
        if demo:
            raise HTTPException(403, "The demo is read-only.")
        document = await read_import(request, Guide)
        try:
            result = await run_in_threadpool(save_guide, config.catalog_dir, document)
        except (ValueError, OSError) as exc:
            raise HTTPException(422, "Unable to save this guide.") from exc
        combined.cache_clear()
        return result

    @app.get("/api/definitions")
    def definitions(project: str = "base", q: str = Query("", max_length=512),
                    kind: Literal["all", "local", "library", "testcase", "suite", "guide", "keyword"] = "all",
                    library: str = "", version: str = "", offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=50)):
        return view(project).explorer.search(q, kind=kind, library=library, version=version, offset=offset, limit=limit)

    @lru_cache(maxsize=1)
    def usage_index(graphs):
        return UsageIndex(dict(graphs))

    @app.get("/api/usages")
    def usages(q: str = Query("", max_length=512), project: str = "base", target: str = "",
               offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=50)):
        items = projects.items.copy()
        index = usage_index(tuple((key, item.graph) for key, item in items.items()))
        focus = index.targets.get((project, target))
        if target and not focus:
            raise HTTPException(404)
        page = index.search(q, offset=offset, limit=limit, focus=focus)
        page["projects"] = [{"id": key, "label": item.label, "demo": item.demo, "persisted": item.persisted or key == "base"}
                            for key, item in items.items()]
        return page

    @app.get("/api/usages/{group}")
    def usage_detail(group: str):
        items = projects.items.copy()
        index = usage_index(tuple((key, item.graph) for key, item in items.items()))
        rows = index.detail(group)
        if not rows:
            raise HTTPException(404)
        return {"items": rows}

    @app.get("/api/overview-id/{ident}")
    def overview_id(ident: str, project: str = "base"):
        get(project)
        key = view("all").graph.ids.get((project, ident))
        if not key:
            raise HTTPException(404, "Unknown definition.")
        return {"id": key}

    @app.get("/api/sites")
    def sites(status: Literal["resolved", "unresolved", "ambiguous", "dynamic"],
              project: str = "base", offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=50)):
        graph = view(project).graph
        matches = [e for edges in graph.edges.values() for e in edges if e["status"] == status]
        return {"total": len(matches), "items": matches[offset:offset+limit]}

    @app.get("/api/stats")
    def stats(project: str = "base"):
        return statistics(view(project).graph)

    @app.get("/api/context/{ident}")
    def context(ident: str, project: str = "base"):
        explorer = view(project).explorer
        if not explorer.graph.definition(ident):
            raise HTTPException(404)
        return explorer.context(ident)

    @app.get("/api/graph/{ident}")
    def diagram(ident: str, project: str = "base", depth: int = Query(2, ge=1, le=4),
                direction: Literal["both", "in", "out"] = "both", structure: bool = False):
        item = view(project)
        graph = item.graph
        roots = None
        if structure or project == "all":
            roots = graph.projects if project == "all" else {project: item.label}
        try:
            diagram = neighborhood(graph, ident, depth, direction, projects=roots)
        except ValueError as exc:
            raise HTTPException(404, "Unknown definition.") from exc
        diagram["layouts"] = graph_layouts(graph, diagram, direction)
        diagram["pending"] = [edge for n in diagram["nodes"] for edge in graph.edges.get(n["id"], ())
                              if not edge["target"]]
        return diagram

    @app.get("/api/impact")
    def compare(library: str, old: str, new: str, project: str = "base"):
        graph = view(project).graph
        try:
            if project == "all":
                return graph.impact(library, old, new)
            visible = [lib for lib in graph.comparison if lib.name.casefold() == library.casefold()
                       or lib in graph.catalogs]
            baseline = Graph(graph.metadata, visible, {**graph.versions, library: old})
            return baseline.impact(library, old, new)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/doctor")
    def doctor(project: str = "base"):
        current = view(project)
        if project == "all":
            checks = []
            for key, graph in current.graph.graphs.items():
                label = current.graph.projects[key]
                for row in diagnose(config, graph=graph, demo=demo, label=label):
                    if "caller" in row:
                        row["caller"] = current.graph.ids[key, row["caller"]]
                        row["candidates"] = [current.graph.ids[key, k] for k in row["candidates"]]
                    checks.append(dict(row, project=key, project_label=label))
            return {"checks": checks}
        return {"checks": diagnose(config, graph=current.graph, demo=demo, label=current.label)}

    @app.post("/api/import/marketsquare")
    async def marketsquare(request: Request):
        from rf_rag.analysis.directory import marketsquare_projects
        require_local_action(request)
        try:
            return await run_in_threadpool(marketsquare_projects)
        except (ValueError, DownloadError, RecursionError) as exc:
            raise HTTPException(502, "Cannot load the MarketSquare directory.") from exc

    @app.get("/api/libraries")
    def libraries(project: str = "base"):
        if project == "all":
            graph = view(project).graph
            return dict(readonly=True, available=[graph.catalog_info(c) for c in graph.catalogs],
                        dependencies=graph.dependencies, collector=False)
        get(project)
        return dict(projects.libraries(project), collector=bool(token and not demo))

    @app.post("/api/import/versions")
    @app.post("/api/import/acquire")
    async def library_choice(request: Request, project: str = "base"):
        get(project)
        cmd = await read_import(request, LibraryChoice)
        listing = request.url.path.endswith("/versions")
        if cmd.generate or cmd.consent:
            if listing or not token or not compare_digest(
                    request.headers.get("x-rf-rag-session", "").encode(), token.encode()):
                raise HTTPException(403, "Use an authorised local collector.")
        try:
            return await run_in_threadpool(projects.choice, project, cmd, list_versions=listing)
        except DownloadError as exc:
            raise HTTPException(502, str(exc)) from exc
        except (ValueError, OSError, RuntimeError, RecursionError) as exc:
            detail = str(exc) if type(exc) is ValueError else "Cannot read the library documentation."
            raise HTTPException(422, detail[:240]) from exc

    @app.post("/api/import/libraries")
    async def library_action(request: Request, project: str = "base"):
        get(project)
        command = await read_import(request, LibraryAction)
        try:
            target = await run_in_threadpool(projects.change, project, command)
            return {"project": target}
        except (ValueError, OSError) as exc:
            raise HTTPException(409, str(exc)[:240]) from exc

    @app.post("/api/import/preview")
    async def preview(request: Request, project: str = "base"):
        get(project)
        source = await read_import(request, Source)
        try:
            return await run_in_threadpool(projects.preview, project, source)
        except RepositoryError as exc:
            return JSONResponse(status_code=422, content={"code": exc.code, "ref": exc.ref, "detail": str(exc)})
        except DownloadError as exc:
            raise HTTPException(502, str(exc)) from exc
        except (ValueError, OSError, RuntimeError, SyntaxError) as exc:
            detail = str(exc) if type(exc) is ValueError else "Invalid or unsupported source."
            raise HTTPException(422, detail[:240]) from exc

    @app.post("/api/import/confirm")
    async def confirm(request: Request, project: str = "base"):
        get(project)
        command = await read_import(request, Confirm)
        try:
            target = await run_in_threadpool(projects.apply, project, command)
            return {"project": target}
        except (ValueError, OSError) as exc:
            raise HTTPException(409, str(exc)) from exc

    return app
