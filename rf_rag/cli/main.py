import click
import uvicorn

from rf_rag.cli.commands.search import search_command
from rf_rag.config.settings import settings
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
    if ctx.invoked_subcommand != "search":
        click.echo(BANNER)


cli.add_command(prepare_model)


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
def search_cmd(query, port, limit, doc_type, mode, root):
    search_command(query, port=port, limit=limit, doc_type=doc_type, mode=mode, root=root)


# -----------------------------------------
# serve
# -----------------------------------------
@cli.command("serve", help="Start the RF-RAG API server")
@click.option("--host", default=None, help="Override host")
@click.option("--port", type=int, default=None, help="Override port")
@click.option("--reload/--no-reload", default=True, help="Auto-reload")
def serve_cmd(host, port, reload):
    uvicorn.run(
        "rf_rag.api.server:app",
        host=host or settings.api_host,
        port=port or settings.api_port,
        reload=reload,
    )


# -----------------------------------------
# menu (mini prompt loop)
# -----------------------------------------
@cli.command("menu", help="Interactive RF-RAG menu")
def menu_cmd():
    click.echo("Entering RF-RAG interactive menu...")
    click.echo("Type 'help' for commands.")

    while True:
        cmd = input("rf-rag> ").strip().lower()

        if cmd in ["exit", "quit"]:
            click.echo("Exiting RF-RAG menu.")
            break

        elif cmd == "help":
            click.echo("""
Available commands:
  help        Show this help
  exit        Quit menu
  quit        Quit menu
  ping        Show configured API URL
""")

        elif cmd == "ping":
            url = f"http://{settings.api_host}:{settings.api_port}/ping"
            click.echo(f"Configured ping URL: {url}")

        elif cmd == "":
            continue

        else:
            click.echo(f"Unknown command: {cmd}")


# -----------------------------------------
# ping (CLI version)
# -----------------------------------------
@cli.command("ping", help="Show the configured ping URL")
def ping_cmd():
    url = f"http://{settings.api_host}:{settings.api_port}/ping"
    click.echo(f"Configured ping URL: {url}")


if __name__ == "__main__":
    cli()