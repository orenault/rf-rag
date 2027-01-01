"""Read the optional project configuration without changing process environment."""
import os
from pathlib import Path
import tomllib


# Public TOML keys map to the existing settings and RF_RAG_ environment variables.
SECTIONS = {
    "api": {"host": "api_host", "port": "api_port"},
    "cli": {"language": "language"},
    "robot": {"languages": "robot_languages"},
    "chroma": {"path": "chroma_persist_dir"},
    "search": {"enabled": "SEARCH_ENABLED", "top_k": "search_top_k",
               "max_distance": "search_max_distance"},
    "embeddings": {"provider": "embeddings_provider", "model": "embeddings_model"},
    "index": {"url_cache": "url_cache_dir"},
    "catalog": {"path": "catalog_dir", "versions": "library_versions", "target_python": "target_python"},
    "plugins": {"enabled": "enabled_plugins"},
    "llm": {"provider": "llm_provider", "model": "llm_model", "endpoint": "llm_endpoint"},
}


def config_path() -> Path:
    return Path(os.environ.get("RF_RAG_CONFIG", "rf-rag.toml")).expanduser().resolve()


def load_toml() -> dict:
    path = config_path()
    if "RF_RAG_CONFIG" not in os.environ and not path.exists():
        return {}
    try:
        with path.open("rb") as stream:
            config = tomllib.load(stream)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc

    values = {}
    for section, table in config.items():
        if section not in SECTIONS or not isinstance(table, dict):
            raise ValueError(f"{path}: unknown or invalid section [{section}]")
        for key, value in table.items():
            field = SECTIONS[section].get(key)
            if field is None:
                raise ValueError(f"{path}: unknown setting {section}.{key}")
            if field in {"chroma_persist_dir", "embeddings_model", "url_cache_dir", "catalog_dir", "target_python"}:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{path}: {section}.{key} must be a non-empty path")
                entry = path.parent / Path(value).expanduser()
                # A venv's bin/python can be a symlink to the global interpreter.
                value = entry.absolute() if field == "target_python" else entry.resolve()
            values[field] = value
    return values
