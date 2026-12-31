from pathlib import Path

from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

from rf_rag.embeddings.base import Embedder


class _LocalMiniLM(ONNXMiniLM_L6_V2):
    """Use Chroma's MiniLM inference, never its automatic downloader."""

    def __init__(self, directory: Path):
        self.DOWNLOAD_PATH = directory
        self.EXTRACTED_FOLDER_NAME = "."
        # Check the files before Chroma imports ONNX Runtime.
        self._download_model_if_not_exists()
        super().__init__(preferred_providers=["CPUExecutionProvider"])

    def _download_model_if_not_exists(self) -> None:
        if not all((self.DOWNLOAD_PATH / name).is_file()
                   for name in ("model.onnx", "tokenizer.json")):
            raise RuntimeError(
                "Missing local MiniLM model. Set RF_RAG_EMBEDDINGS_MODEL "
                "to the directory containing model.onnx and tokenizer.json."
            )


class LocalMiniLMEmbedder(Embedder):
    def __init__(self, directory: Path):
        self.model = _LocalMiniLM(directory)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vector.tolist() for vector in self.model(texts)]
