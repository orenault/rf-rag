"""Public contract for installed, explicitly enabled workspace indexers."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class PluginDocument:
    """One definition in a local source file, independent of the vector backend."""

    type: Literal["keyword", "testcase"]
    name: str
    source: str | Path
    documentation: str | None = None
    lineno: int | None = None
    calls: tuple[str, ...] = ()


class BasePluginIndexer(ABC):
    """Index a local workspace. The name must match the installed entry point."""

    name: str

    @abstractmethod
    def can_index(self, path_or_url: str) -> bool:
        """Return whether this workspace contains supported sources."""

    @abstractmethod
    def index(self, path_or_url: str) -> list[PluginDocument]:
        """Return the definitions found without executing the source files."""
