from pathlib import Path

from chromadb import Collection
from chromadb.errors import NotFoundError

from rf_rag.config.settings import Settings
from rf_rag.core.keyword_names import keyword_key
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


def _query_hits(
    collection: Collection, vectors: list[list[float]], limit: int, where: dict | None,
    max_distance: float | None,
) -> list[dict]:
    results = collection.query(
        query_embeddings=vectors,
        n_results=limit,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    hits = []
    for doc_id, content, metadata, distance in zip(
        results["ids"][0], results["documents"][0], results["metadatas"][0],
        results["distances"][0], strict=True,
    ):
        if max_distance is not None and distance > max_distance:
            continue
        public_metadata = dict(metadata)
        public_metadata.pop("_keyword_key", None)
        hits.append({
            "id": doc_id, "content": content, "metadata": public_metadata, "score": distance,
        })
    return hits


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
    # Prioritize exact names before applying the limit, even outside the semantic top K.
    exact = []
    name = keyword_key(query)
    if name and doc_type in (None, "keyword"):
        exact = _query_hits(
            collection, vectors, limit,
            {"$and": [{"type": "keyword"}, {"_keyword_key": name}]},
            settings.search_max_distance,
        )
        if len(exact) == limit:
            return "ready", exact

    where = {"type": doc_type} if doc_type else None
    semantic = _query_hits(collection, vectors, limit, where, settings.search_max_distance)
    hits = {hit["id"]: hit for hit in exact}
    for hit in semantic:
        hits.setdefault(hit["id"], hit)
    return "ready", list(hits.values())[:limit]
