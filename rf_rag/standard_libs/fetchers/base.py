from abc import ABC, abstractmethod
from typing import Any


class LibraryDocsFetcher(ABC):
    """
    Base interface for fetching documentation from a library source.
    """

    @abstractmethod
    def fetch(self, import_name: str) -> list[dict[str, Any]]:
        """
        Fetch raw documentation data for a library.

        Returned structure is implementation-specific and
        intentionally NOT RF-RAG formatted.
        """
        raise NotImplementedError
