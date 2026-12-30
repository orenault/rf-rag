from pathlib import Path
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
import tomllib  # Python 3.11+ only

from rf_rag import __version__


class Settings(BaseSettings):
    """
    Global application settings.

    Sources :
    - pyproject.toml : metadata (name, description, version)
    - default values
    - .env (optionnel, pas encore utilisé)
    """

    # --- Metadata (chargées depuis pyproject.toml) ---
    # Par défaut, on met les valeurs du pyproject pour que les tests passent
    # même si jamais le chargement du pyproject ne se fait pas pour une raison X.
    app_name: str = "rf-rag"
    description: str = "RAG engine for Robot Framework (keywords, tests, libraries)."
    version: str = __version__

    SEARCH_ENABLED: bool = False
    search_top_k: int = Field(default=5, ge=1, le=50)
    search_max_distance: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    embeddings_provider: Literal["onnx", "sentence"] = "onnx"
    embeddings_model: Path = (
        Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2" / "onnx"
    )

    # --- API settings ---
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    debug: bool = True  # important for Uvicorn dev reload

    # --- Chroma settings ---
    chroma_api_impl: str = "local"
    chroma_persist_dir: str = "./.chroma"

    model_config = SettingsConfigDict(env_prefix="RF_RAG_")

    def load_metadata_from_pyproject(self) -> None:
        """
        Charge automatiquement depuis pyproject.toml :
        - project.name
        - project.description
        - project.version

        C’est exécuté au démarrage de l’application.
        """
        # __file__ = rf_rag/config/settings.py
        # parents[0] = config
        # parents[1] = rf_rag
        # parents[2] = racine du projet => pyproject.toml à cet endroit.
        pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
        if not pyproject.exists():
            return

        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        project = data.get("project", {})

        # Do not read metadata from an unrelated project next to an installed package.
        if project.get("name") != "rf-rag":
            return

        self.app_name = project.get("name", self.app_name)
        self.description = project.get("description", self.description)
        self.version = project.get("version", self.version)


# --- Instance globale ---
settings = Settings()
settings.load_metadata_from_pyproject()
