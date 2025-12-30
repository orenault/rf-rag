from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RAGDocument:
    """
    Canonical RF-RAG document.

    This model is backend-agnostic and serializable.
    """
    id: str
    type: str
    source: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
