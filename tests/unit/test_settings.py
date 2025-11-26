from rf_rag.config.settings import settings

def test_settings_defaults():
    assert settings.app_name == "rf-rag"      # récupéré depuis pyproject.toml
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert isinstance(settings.debug, bool)


