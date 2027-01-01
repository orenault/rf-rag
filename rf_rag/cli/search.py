import click

from rf_rag.cli.i18n import tr


def format_search_results(results: list[dict], *, output=None) -> None:
    """Display server order and distinguish literal matches from vector distances."""
    if not results:
        click.echo(tr("empty"), file=output)
        return

    for rank, hit in enumerate(results, start=1):
        metadata = hit.get("metadata") or {}
        name = metadata.get("name") or hit.get("id", "Unknown")
        kind = metadata.get("type", "document")
        parent = metadata.get("parent") or metadata.get("suite")
        if metadata.get("version"):
            parent = f"{parent} {metadata['version']}"
        label = f"{name} ({parent})" if parent else name
        if "match" in hit:
            reason = tr(hit["match"])
            detail = f"{tr('match')}: {reason}"
        else:
            detail = f"{tr('distance')}: {hit['score']:.4f}"
        click.echo(f"{rank}. [{kind}] {label} | {detail}", file=output, color=False)
        info = metadata.get("availability")
        if isinstance(info, dict) and info.get("installation") in {
            "installed", "not_installed", "different_version", "unknown"
        }:
            state = tr("env_" + info["installation"])
            if info.get("installed_version"):
                state += " · " + str(info["installed_version"])
            if info.get("dependency_action") in {"reuse", "add_import", "install_declared", "change_version",
                                                  "add_dependency", "verify_environment"}:
                state += " · " + tr("need_" + info["dependency_action"])
            click.echo(f"   {state}", file=output, color=False)
        if metadata.get("origin") == "static":
            click.echo(f"   {tr('static_hint')}", file=output, color=False)
        if metadata.get("source"):
            click.echo(f"   {metadata['source']}", file=output, color=False)
        description = metadata.get("documentation")
        if not description and not metadata:
            description = hit.get("content")
        if description:
            click.echo(f"   {' '.join(description.split())}", file=output, color=False)
