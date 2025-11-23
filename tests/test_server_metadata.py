from rf_rag.config.settings import settings
from rf_rag.api.server import app

def test_app_metadata():
    """
    Ensure FastAPI metadata comes from settings.
    """
    assert app.title == settings.app_name
    assert app.version == settings.version
    assert app.description == settings.description
