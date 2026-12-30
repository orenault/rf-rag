import click


def format_search_results(results: list[dict]) -> None:
    """Display matches in server order, with distances rather than confidence scores."""
    if not results:
        click.echo("No matching documents.")
        return

    for rank, hit in enumerate(results, start=1):
        metadata = hit.get("metadata") or {}
        name = metadata.get("name") or hit.get("id", "Unknown")
        kind = metadata.get("type", "document")
        parent = metadata.get("parent") or metadata.get("suite")
        label = f"{name} ({parent})" if parent else name
        click.echo(f"{rank}. [{kind}] {label} | distance: {hit['score']:.4f}")
        if metadata.get("source"):
            click.echo(f"   {metadata['source']}")
        description = metadata.get("documentation")
        if not description and not metadata:
            description = hit.get("content")
        if description:
            click.echo(f"   {' '.join(description.split())}")
