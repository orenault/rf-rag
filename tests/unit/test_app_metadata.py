from rf_rag.api.server import app
from rf_rag.config.settings import settings

def test_app_title():
    assert app.title == settings.app_name
    assert app.title == "rf-rag"

def test_app_version():
    assert app.version == settings.version
    assert app.version == "0.1.0"
