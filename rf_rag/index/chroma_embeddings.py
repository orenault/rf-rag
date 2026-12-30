from __future__ import annotations

from pathlib import Path
from typing import Iterable

from chromadb.api import ClientAPI

from rf_rag.core.keyword_names import keyword_key
from rf_rag.index.documents import KeywordDocument, TestCaseDocument, document_record


def index_documents_with_embeddings(
    client: ClientAPI,
    documents: Iterable[KeywordDocument | TestCaseDocument],
    collection: str,
    *,
    workspace: Path | None = None,
) -> None:
    """Upsert explicit vectors and remove stale documents only within this workspace."""
    ids = []
    contents = []
    metadatas = []
    embeddings = []

    for doc in documents:
        if not doc.embedding:
            raise ValueError("A non-empty embedding is required for every document.")
        doc_id, metadata = document_record(doc, workspace)
        if metadata["type"] == "keyword" and metadata["name"]:
            metadata["_keyword_key"] = keyword_key(metadata["name"])
        ids.append(doc_id)
        contents.append(doc.content)
        metadatas.append(metadata)
        embeddings.append(doc.embedding)

    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate document identity within a workspace.")

    target = client.get_or_create_collection(name=collection, embedding_function=None)
    previous = set()
    if workspace is not None:
        previous = set(target.get(where={"workspace": str(workspace)}, include=[])["ids"])
    if ids:
        target.upsert(ids=ids, documents=contents, metadatas=metadatas, embeddings=embeddings)
    stale = previous.difference(ids)
    if stale:
        target.delete(ids=sorted(stale))
