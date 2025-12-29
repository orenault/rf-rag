from abc import ABC, abstractmethod
from typing import List


class Embedder(ABC):
    """Abstract embedder interface."""

    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError
