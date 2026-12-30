import click

from rf_rag.cli.client import get
from rf_rag.cli.i18n import tr


def read_stats(port=None, *, timeout=15):
    data = get("/stats?index=true", port=port, timeout=timeout)
    try:
        catalogue = data["standard_libraries"]["count"]
        enabled = data["index"]["enabled"]
        documents = data["index"]["documents"]
    except (TypeError, KeyError) as exc:
        raise click.ClickException(tr("invalid_response")) from exc
    if not isinstance(enabled, bool) or not all(type(n) is int and n >= 0 for n in (catalogue, documents)):
        raise click.ClickException(tr("invalid_response"))
    return catalogue, documents if enabled else None


def show_stats(client):
    """Keep the original API client helper available to Python callers."""
    data = client.get("/stats").json()
    click.echo("RF-RAG statistics")
    click.echo(f"Standard libraries (catalogue): {data['standard_libraries']['count']}")


def stats_command(port=None, *, output=None):
    catalogue, documents = read_stats(port)
    click.echo(f"{tr('catalog')}: {catalogue}", file=output)
    if documents is None:
        click.echo(f"{tr('semantic')}: {tr('disabled')}", file=output)
    else:
        click.echo(f"{tr('documents')}: {documents}", file=output)
