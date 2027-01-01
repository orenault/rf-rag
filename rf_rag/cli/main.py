import click
import uvicorn
import sys
import json

try:
    from rf_rag.config.settings import settings
except (ValueError, OSError, RuntimeError) as exc:
    if sys.argv[1:2] == ["doctor"] and "--json" in sys.argv:
        click.echo(json.dumps({"checks": [{"check": "configuration", "status": "error",
                                           "detail": str(exc)}]}))
        raise SystemExit(1) from exc
    raise SystemExit(f"RF-RAG configuration error: {exc}") from exc

from rf_rag.cli.browser import browse
from rf_rag.cli.commands.analysis import catalog, doctor, web
from rf_rag.cli.commands import libraries as _libraries  # registers catalog subcommands
from rf_rag.cli.commands.config import config_command
from rf_rag.cli.commands.index import index_command
from rf_rag.cli.commands.search import search_command
from rf_rag.cli.menu import menu
from rf_rag.cli.stats import stats_command
from rf_rag.embeddings.prepare_model import prepare_model


BANNER = f"""
=============================
   RF-RAG — v{settings.version}
=============================
"""


@click.group(help="RF-RAG command-line interface")
@click.version_option(version=settings.version, prog_name="rf-rag")
@click.pass_context
def cli(ctx):
    """Main CLI entrypoint."""
    if ctx.invoked_subcommand not in ("search", "menu", "stats", "index", "config", "catalog",
                                     "doctor", "web", "browse"):
        click.echo(BANNER)


cli.add_command(prepare_model)
cli.add_command(catalog)
cli.add_command(doctor)
cli.add_command(web)
cli.add_command(browse)


@cli.command("search", help="Search keywords and test cases on the RF-RAG server.")
@click.argument("query")
@click.option(
    "--port", type=click.IntRange(1, 65535),
    help="Server port (defaults to RF_RAG_API_PORT or 8000).",
)
@click.option("--limit", type=click.IntRange(1, 50), help="Override the server's result limit (1-50).")
@click.option("--doc-type", type=click.Choice(["keyword", "testcase"]), help="Filter by document type.")
@click.option("--mode", type=click.Choice(["semantic", "text"]), default="semantic", show_default=True)
@click.option("--root", help="Server workspace directory for text search (default: server working directory).")
@click.option("--catalog", "include_catalog", is_flag=True, help="Include library snapshots in text mode.")
@click.option("--installed-only", is_flag=True, help="With --catalog, keep only installed versions of external libraries.")
def search_cmd(query, port, limit, doc_type, mode, root, include_catalog, installed_only):
    search_command(query, port=port, limit=limit, doc_type=doc_type, mode=mode, root=root,
                   include_catalog=include_catalog, installed_only=installed_only)


# -----------------------------------------
# serve
# -----------------------------------------
@cli.command("serve", help="Start the RF-RAG API server")
@click.option("--host", default=None, help="Override host")
@click.option("--port", type=click.IntRange(1, 65535), default=None, help="Override port")
@click.option("--reload/--no-reload", default=True, help="Auto-reload")
def serve_cmd(host, port, reload):
    uvicorn.run(
        "rf_rag.api.server:app",
        host=host or settings.api_host,
        port=port or settings.api_port,
        reload=reload,
        ws="none",  # HTTP API only; do not load optional WebSocket protocols.
    )


def server_port(function):
    return click.option("--port", type=click.IntRange(1, 65535),
                        help="Override the configured server port.")(function)


@cli.group("index", help="Index a workspace on the RF-RAG server.")
def index_group():
    pass


@index_group.command("local", help="Index a folder on the server.")
@click.argument("root", required=False, default=".")
@server_port
def index_local_cmd(root, port):
    index_command("local", root, port=port)


@index_group.command("url", help="Import a public HTTPS RF file or workspace ZIP.")
@click.argument("url")
@server_port
def index_url_cmd(url, port):
    index_command("url", url, port=port)


@cli.command("stats", help="Show the library catalogue and the active vector index.")
@server_port
def stats_cmd(port):
    stats_command(port)


@cli.command("config", help="Show the effective local configuration.")
def config_cmd():
    config_command()


@cli.command("menu", help="Interactive RF-RAG menu")
@server_port
def menu_cmd(port):
    menu(port or settings.api_port)


# -----------------------------------------
# ping (CLI version)
# -----------------------------------------
@cli.command("ping", help="Show the configured ping URL")
def ping_cmd():
    url = f"http://{settings.api_host}:{settings.api_port}/ping"
    click.echo(f"Configured ping URL: {url}")


if __name__ == "__main__":
    cli()
