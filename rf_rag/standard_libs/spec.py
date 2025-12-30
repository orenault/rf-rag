from dataclasses import dataclass
from typing import Literal


LibraryCategory = Literal["core", "external"]


@dataclass(frozen=True)
class StandardLibrarySpec:
    """
    Specification of a standard Robot Framework library
    to be pre-indexed in RF-RAG.
    """
    name: str
    category: LibraryCategory
    import_name: str
    documentation_source: Literal["robot", "python"]
