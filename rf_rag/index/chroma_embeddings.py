from typing import Iterable

from rf_rag.index.documents import KeywordDocument, TestCaseDocument
from rf_rag.chroma.client import ChromaClient


def index_documents_with_embeddings(
    client: ChromaClient,
    documents: Iterable[KeywordDocument | TestCaseDocument],
    collection: str,
):
    ids = []
    contents = []
    metadatas = []
    embeddings = []

    for doc in documents:
        if doc.embedding is None:
            continue

        ids.append(doc.id or doc.name)
        contents.append(doc.content)
        metadatas.append(doc.metadata or {})
        embeddings.append(doc.embedding)

    client.add(
        collection_name=collection,
        ids=ids,
        documents=contents,
        metadatas=metadatas,
        embeddings=embeddings,
    )
