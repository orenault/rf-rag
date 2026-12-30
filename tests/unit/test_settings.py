import pytest
from pydantic import ValidationError

from rf_rag.config.settings import Settings, settings


def test_settings_defaults():
    assert settings.app_name == "rf-rag"      # récupéré depuis pyproject.toml
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert isinstance(settings.debug, bool)


@pytest.mark.parametrize(("key", "value"), [
    ("RF_RAG_SEARCH_TOP_K", "0"),
    ("RF_RAG_SEARCH_TOP_K", "51"),
    ("RF_RAG_SEARCH_MAX_DISTANCE", "-1"),
    ("RF_RAG_SEARCH_MAX_DISTANCE", "nan"),
    ("RF_RAG_SEARCH_MAX_DISTANCE", "inf"),
])
def test_invalid_search_settings_are_rejected(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError, match=key.removeprefix("RF_RAG_").lower()):
        Settings()
