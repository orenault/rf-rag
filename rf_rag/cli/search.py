import click


def format_search_results(results: list[dict]) -> None:
    """Display server order and distinguish literal matches from vector distances."""
    if not results:
        click.echo("No matching documents.")
        return

    for rank, hit in enumerate(results, start=1):
        metadata = hit.get("metadata") or {}
        name = metadata.get("name") or hit.get("id", "Unknown")
        kind = metadata.get("type", "document")
        parent = metadata.get("parent") or metadata.get("suite")
        label = f"{name} ({parent})" if parent else name
        if "match" in hit:
            reason = hit["match"].replace("_", " ")
            detail = f"match: {reason}"
        else:
            detail = f"distance: {hit['score']:.4f}"
        click.echo(f"{rank}. [{kind}] {label} | {detail}")
        if metadata.get("source"):
            click.echo(f"   {metadata['source']}")
        description = metadata.get("documentation")
        if not description and not metadata:
            description = hit.get("content")
        if description:
            click.echo(f"   {' '.join(description.split())}")
