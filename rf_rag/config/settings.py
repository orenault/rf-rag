from pathlib import Path
from pydantic_settings import BaseSettings
import tomllib  # Python 3.11+ only

class Settings(BaseSettings):
    """
    Global application settings.

    Sources :
    - pyproject.toml : metadata (name, description, version)
    - default values
    - .env (optionnel, pas encore utilisé)
    """

    # --- Metadata (chargées depuis pyproject.toml) ---
    app_name: str = "RF-RAG"
    description: str = "Missing description"
    version: str = "0.0.0"

    # --- API settings ---
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    debug: bool = True  # important for Uvicorn dev reload

    # --- Chroma settings ---
    chroma_api_impl: str = "local"
    chroma_persist_dir: str = "./.chroma"

    class Config:
        env_prefix = "RF_RAG_"  # pour plus tard

    def load_metadata_from_pyproject(self) -> None:
        """
        Charge automatiquement depuis pyproject.toml :
        - project.name
        - project.description
        - project.version

        C’est exécuté au démarrage de l’application.
        """
        pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
        if not pyproject.exists():
            return

        data = tomllib.loads(pyproject.read_text())
        project = data.get("project", {})

        self.app_name = project.get("name", self.app_name)
        self.description = project.get("description", self.description)
        self.version = project.get("version", self.version)


# --- Instance globale ---
settings = Settings()
settings.load_metadata_from_pyproject()
