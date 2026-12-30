from typing import List
from rf_rag.embeddings.base import Embedder


class SentenceTransformerEmbedder(Embedder):
    def __init__(self, model_name: str):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "SentenceTransformers is not installed. "
                "Install rf-rag with embeddings support."
            ) from exc

        self.model = SentenceTransformer(model_name, local_files_only=True)

    def embed(self, texts: List[str]) -> List[List[float]]:
        return self.model.encode(texts, convert_to_numpy=True).tolist()
