import json
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode

import click

from rf_rag.cli.search import format_search_results
from rf_rag.config.settings import settings


def _fetch_results(port: int, params: dict) -> dict:
    # Connect directly to the configured server without proxy discovery or redirects.
    host = settings.api_host
    connection = HTTPConnection(host, port, timeout=15)
    try:
        connection.request("GET", "/search?" + urlencode(params))
        response = connection.getresponse()
        body = response.read()
    except (OSError, HTTPException) as exc:
        raise click.ClickException(
            f"Cannot reach RF-RAG at {host}:{port}. Check the server and port."
        ) from exc
    finally:
        connection.close()

    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise click.ClickException(
            f"Invalid response from {host}:{port} (HTTP {response.status})."
        ) from exc
    if not isinstance(payload, dict):
        raise click.ClickException("Invalid response from RF-RAG.")
    if response.status != 200:
        detail = payload.get("detail", "Search failed.")
        raise click.ClickException(f"HTTP {response.status}: {detail}")
    return payload


def search_command(
    query: str, *, port: int | None = None, limit: int | None = None, doc_type: str | None = None,
    mode: str = "semantic", root: str | None = None,
) -> None:
    query = query.strip()
    if not query:
        raise click.UsageError("The search query cannot be blank.")

    if root is not None and mode != "text":
        raise click.UsageError("--root requires --mode text.")

    params = {"q": query}
    if limit is not None:
        params["limit"] = limit
    if doc_type:
        params["doc_type"] = doc_type
    if mode == "text":
        params["mode"] = mode
        if root is not None:
            params["root"] = root
    payload = _fetch_results(settings.api_port if port is None else port, params)
    status = payload.get("status")
    if status == "disabled":
        raise click.ClickException("Search is disabled. Set RF_RAG_SEARCH_ENABLED=true on the server.")
    if status == "not_indexed":
        raise click.ClickException("No index available. Run POST /index/local on this server first.")

    results = payload.get("results")
    if status != "ready" or not isinstance(results, list) or payload.get("mode", "semantic") != mode:
        raise click.ClickException("Invalid search response from RF-RAG.")
    for hit in results:
        if not isinstance(hit, dict) or not isinstance(hit.get("metadata"), dict):
            raise click.ClickException("Invalid search result from RF-RAG.")
        if mode == "text":
            valid = hit.get("match") in ("exact_name", "name", "documentation")
        else:
            valid = isinstance(hit.get("score"), (int, float))
        if not valid:
            raise click.ClickException("Invalid search result from RF-RAG.")
    format_search_results(results)
