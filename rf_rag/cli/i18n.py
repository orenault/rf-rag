"""Load packaged UTF-8 messages, with English fallback per key."""
from functools import lru_cache
from importlib.resources import files
import json

from rf_rag.config.settings import settings


def _read(language: str) -> dict[str, str]:
    data = files("rf_rag.cli").joinpath("locales", f"{language}.json")
    return json.loads(data.read_text(encoding="utf-8"))


@lru_cache(maxsize=3)
def _catalog(language: str) -> dict[str, str]:
    english = _read("en")
    if language not in {"fr", "de"}:
        return english
    try:
        translations = _read(language)
    except (OSError, ValueError):
        return english
    if not isinstance(translations, dict):
        return english
    return {**english, **{k: v for k, v in translations.items() if isinstance(v, str) and v}}


def language_code() -> str:
    code = settings.language.lower().replace("_", "-").split("-")[0]
    return code if code in {"fr", "de"} else "en"


def tr(key: str, **values) -> str:
    return _catalog(language_code())[key].format(**values)
