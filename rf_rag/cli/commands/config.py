import click

from rf_rag.cli.i18n import language_code, tr
from rf_rag.config.settings import settings
from rf_rag.config.toml import config_path


def config_command(*, port=None, output=None):
    """Display effective values without dumping environment variables or secrets."""
    path = config_path()
    rows = {
        tr("file"): path if path.is_file() else tr("defaults"),
        "API": f"{settings.api_host}:{port or settings.api_port}",
        tr("language"): language_code(),
        "Chroma": settings.chroma_persist_dir or tr("memory"),
        "Catalog": settings.catalog_dir,
        tr("semantic"): tr("enabled" if settings.SEARCH_ENABLED else "disabled"),
        tr("limit"): settings.search_top_k,
        tr("threshold"): (settings.search_max_distance
                          if settings.search_max_distance is not None else tr("unlimited")),
        "Embeddings": f"{settings.embeddings_provider} ({settings.embeddings_model})",
        tr("cache"): settings.url_cache_dir,
        tr("llm"): settings.llm_provider,
    }
    if settings.target_python:
        rows[tr("targetEnv")] = settings.target_python
    if settings.enabled_plugins:
        rows["Plugins"] = ", ".join(settings.enabled_plugins)
    if settings.llm_model:
        rows["LLM model"] = settings.llm_model
    if settings.llm_endpoint:
        rows["LLM endpoint"] = settings.llm_endpoint
    for key, value in rows.items():
        click.echo(f"{key}: {value}", file=output, color=False)
