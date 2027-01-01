from pathlib import Path
from typing import Annotated, Literal
from pydantic import AnyHttpUrl, Field, StringConstraints, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
import tomllib  # Python 3.11+ only

from rf_rag import __version__
from rf_rag.config.toml import load_toml


PluginName = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")]


class Settings(BaseSettings):
    """Runtime settings. Explicit values take precedence over environment and TOML."""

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

    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    debug: bool = True
    language: str = "en"
    robot_languages: tuple[str, ...] = ()
    chroma_api_impl: str = "local"
    chroma_persist_dir: Path | None = None
    url_cache_dir: Path = Path.home() / ".cache" / "rf-rag" / "workspaces"
    catalog_dir: Path = Path.home() / ".cache" / "rf-rag" / "catalogs"
    target_python: Path | None = None
    library_versions: dict[str, str] = Field(default_factory=dict)

    enabled_plugins: tuple[PluginName, ...] = ()

    # Reserved for consumers of RF-RAG context; never used to call a model.
    llm_provider: Literal["disabled", "local", "remote"] = "disabled"
    llm_model: str | None = None
    llm_endpoint: AnyHttpUrl | None = None

    model_config = SettingsConfigDict(env_prefix="RF_RAG_", hide_input_in_errors=True)

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return init_settings, env_settings, load_toml

    @field_validator("library_versions")
    @classmethod
    def validate_pins(cls, versions: dict[str, str]) -> dict[str, str]:
        pins = {}
        for name, value in versions.items():
            name = name.strip().casefold()
            if not name or not value.strip() or name in pins:
                raise ValueError("Provide one non-empty version per library.")
            pins[name] = value.strip()
        return pins

    @field_validator("enabled_plugins")
    @classmethod
    def unique_plugins(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(names)) != len(names):
            raise ValueError("A plugin can be enabled only once.")
        return names

    @field_validator("robot_languages")
    @classmethod
    def validate_robot_languages(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        from rf_rag.parser.locales import language_codes
        return language_codes((), names, strict=True)

    @field_validator("api_host", "language")
    @classmethod
    def non_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A non-empty value is required.")
        return value

    @field_validator("chroma_persist_dir", "url_cache_dir", "catalog_dir", "embeddings_model", "target_python", mode="before")
    @classmethod
    def validate_path(cls, value):
        if isinstance(value, str) and not value.strip():
            raise ValueError("A non-empty path is required.")
        return value

    @field_validator("llm_endpoint")
    @classmethod
    def no_credentials(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value and (value.username or value.password or value.query or value.fragment):
            raise ValueError("Use an endpoint without credentials, query or fragment.")
        return value

    def load_metadata_from_pyproject(self) -> None:
        """Read metadata from a source checkout, not an unrelated installed project."""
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


settings = Settings()
settings.load_metadata_from_pyproject()
