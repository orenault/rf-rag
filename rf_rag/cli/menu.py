"""Interactive front end for the same commands as the non-interactive CLI."""
import click
from rich.console import Console
from rich.text import Text

from rf_rag.cli.commands.config import config_command
from rf_rag.cli.commands.index import index_command
from rf_rag.cli.commands.search import search_command
from rf_rag.cli.i18n import tr
from rf_rag.cli.stats import read_stats, stats_command
from rf_rag.config.settings import settings


COMMANDS = ("index", "url", "search", "stats", "config", "quit")


def dashboard(port: int, *, compact=False) -> Text:
    bar = Text(f"RF-RAG — v{settings.version}", style="bold cyan")
    bar.append(f"  |  {settings.api_host}:{port}")
    try:
        catalogue, documents = read_stats(port, timeout=2)
    except click.ClickException:
        bar.append(f"  |  {tr('offline')}", style="yellow")
    else:
        label = tr("libraries" if compact else "catalog")
        bar.append(f"  |  {label}: {catalogue}")
        if documents is None:
            status = tr("semantic_off") if compact else f"{tr('semantic')}: {tr('disabled')}"
        else:
            status = f"{tr('indexed' if compact else 'documents')}: {documents}"
        bar.append(f"  |  {status}")
    return bar


def show_commands():
    for number, name in enumerate(COMMANDS, 1):
        click.echo(f"{number}. {name:<8} {tr(name)}")
    click.echo(f"   help     {tr('help')}  |  ping  {tr('ping')}")


def menu(port: int):
    if (click.get_text_stream("stdin").isatty()
            and click.get_text_stream("stdout").isatty()):
        from rf_rag.cli.terminal import run_menu

        run_menu(port)
        return
    _text_menu(port)


def _text_menu(port: int):
    """Keep redirected input and scripted sessions non-interactive."""
    workspace = "."
    Console().print(dashboard(port))
    show_commands()
    while True:
        try:
            choice = click.prompt("rf-rag", prompt_suffix="> ", default="", show_default=False)
            choice = choice.strip().lower()
            if choice in ("exit", "quit", "6"):
                return
            if choice in ("1", "index", "local"):
                source = click.prompt(tr("root"), default=workspace)
                workspace = index_command("local", source, port=port)
                Console().print(dashboard(port))
            elif choice in ("2", "url"):
                workspace = index_command("url", click.prompt(tr("source")).strip(), port=port)
                Console().print(dashboard(port))
            elif choice in ("3", "search"):
                query = click.prompt(tr("query"))
                mode = click.prompt(tr("mode"), default="text",
                                    type=click.Choice(["text", "semantic"]), show_choices=False)
                root = click.prompt(tr("root"), default=workspace) if mode == "text" else None
                search_command(query, mode=mode, root=root, port=port)
            elif choice in ("4", "stats"):
                stats_command(port)
            elif choice in ("5", "config"):
                config_command()
            elif choice == "ping":
                click.echo(f"http://{settings.api_host}:{port}/ping")
            elif choice == "help":
                Console().print(dashboard(port))
                show_commands()
            elif choice:
                click.echo(tr("unknown"))
        except click.Abort:
            return
        except click.ClickException as exc:
            exc.show()
