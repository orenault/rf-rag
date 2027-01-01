from http.client import HTTPConnection
from urllib.parse import urlencode

import click

from rf_rag.cli.client import decode, request
from rf_rag.cli.i18n import tr
from rf_rag.cli.search import format_search_results
from rf_rag.config.settings import settings


def _fetch_results(port: int, params: dict) -> dict:
    with request("/search?" + urlencode(params), port=port, connection_class=HTTPConnection) as response:
        return decode(response.read())


def search_command(
    query: str, *, port: int | None = None, limit: int | None = None, doc_type: str | None = None,
    mode: str = "semantic", root: str | None = None, output=None, include_catalog=False, installed_only=False,
) -> None:
    query = query.strip()
    if not query:
        raise click.UsageError(tr("empty_query"))

    if installed_only and not include_catalog:
        raise click.UsageError("--installed-only requires --catalog and --mode text.")
    if include_catalog and mode != "text":
        raise click.UsageError("--catalog requires --mode text.")
    if root is not None and mode != "text":
        raise click.UsageError("--root requires --mode text.")

    params = {"q": query}
    if limit is not None:
        params["limit"] = limit
    if doc_type:
        params["doc_type"] = doc_type
    if mode == "text":
        params["mode"] = mode
        if include_catalog:
            params["include_catalog"] = "true"
            if installed_only:
                params["installed_only"] = "true"
        if root is not None:
            params["root"] = root
    payload = _fetch_results(settings.api_port if port is None else port, params)
    status = payload.get("status")
    if status == "disabled":
        raise click.ClickException(tr("search_disabled"))
    if status == "not_indexed":
        raise click.ClickException(tr("not_indexed"))

    results = payload.get("results")
    if status != "ready" or not isinstance(results, list) or payload.get("mode", "semantic") != mode:
        raise click.ClickException(tr("bad_search"))
    for hit in results:
        if not isinstance(hit, dict) or not isinstance(hit.get("metadata"), dict):
            raise click.ClickException(tr("bad_hit"))
        if mode == "text":
            valid = hit.get("match") in ("exact_name", "name", "documentation")
        else:
            valid = isinstance(hit.get("score"), (int, float))
        if not valid:
            raise click.ClickException(tr("bad_hit"))
    format_search_results(results, output=output)
