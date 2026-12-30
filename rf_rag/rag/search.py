from pathlib import Path

from chromadb.errors import NotFoundError

from rf_rag.config.settings import Settings
from rf_rag.embeddings.factory import create_embedder
from rf_rag.embeddings.pipeline import KeywordEmbeddingPipeline
from rf_rag.embeddings.testcase_pipeline import TestCaseEmbeddingPipeline
from rf_rag.index.chroma_embeddings import index_documents_with_embeddings
from rf_rag.index.documents import KeywordDocument, TestCaseDocument
from rf_rag.rag.chroma_client import get_chroma_client


COLLECTION_NAME = "rf-rag"


def index_workspace(
    settings: Settings,
    workspace: Path,
    keywords: list[KeywordDocument],
    testcases: list[TestCaseDocument],
) -> None:
    embedder = create_embedder(settings)
    documents = [
        *KeywordEmbeddingPipeline(embedder).embed(keywords),
        *TestCaseEmbeddingPipeline(embedder).embed(testcases),
    ]
    index_documents_with_embeddings(get_chroma_client(), documents, COLLECTION_NAME, workspace=workspace)


def search_documents(
    settings: Settings, query: str, limit: int, doc_type: str | None
) -> tuple[str, list[dict]]:
    try:
        collection = get_chroma_client().get_collection(
            name=COLLECTION_NAME, embedding_function=None
        )
    except NotFoundError:
        return "not_indexed", []
    if collection.count() == 0:
        return "not_indexed", []

    vectors = create_embedder(settings).embed([query])
    results = collection.query(
        query_embeddings=vectors,
        n_results=limit,
        where={"type": doc_type} if doc_type else None,
        include=["documents", "metadatas", "distances"],
    )
    hits = [
        {"id": doc_id, "content": content, "metadata": metadata, "score": distance}
        for doc_id, content, metadata, distance in zip(
            results["ids"][0], results["documents"][0], results["metadatas"][0],
            results["distances"][0], strict=True,
        )
    ]
    return "ready", hits
