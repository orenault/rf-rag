import json
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode

import click

from rf_rag.cli.search import format_search_results
from rf_rag.config.settings import settings


def _fetch_results(query: str, port: int, limit: int, doc_type: str | None) -> dict:
    params = {"q": query, "limit": limit}
    if doc_type:
        params["doc_type"] = doc_type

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
    query: str, *, port: int | None = None, limit: int = 5, doc_type: str | None = None
) -> None:
    query = query.strip()
    if not query:
        raise click.UsageError("The search query cannot be blank.")

    payload = _fetch_results(query, settings.api_port if port is None else port, limit, doc_type)
    status = payload.get("status")
    if status == "disabled":
        raise click.ClickException("Search is disabled. Set RF_RAG_SEARCH_ENABLED=true on the server.")
    if status == "not_indexed":
        raise click.ClickException("No index available. Run POST /index/local on this server first.")

    results = payload.get("results")
    if status != "ready" or not isinstance(results, list):
        raise click.ClickException("Invalid search response from RF-RAG.")
    if any(
        not isinstance(hit, dict)
        or not isinstance(hit.get("score"), (int, float))
        or not isinstance(hit.get("metadata"), dict)
        for hit in results
    ):
        raise click.ClickException("Invalid search result from RF-RAG.")
    format_search_results(results)
