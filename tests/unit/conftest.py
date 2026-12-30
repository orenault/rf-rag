import pytest


@pytest.fixture
def english_cli(monkeypatch):
    """Keep English CLI assertions independent of the user's language setting."""
    from rf_rag.config.settings import settings

    monkeypatch.setattr(settings, "language", "en")
