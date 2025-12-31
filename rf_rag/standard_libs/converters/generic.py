from rf_rag.rag.document import RAGDocument
from rf_rag.standard_libs.snapshots.loader import LibrarySnapshot


def convert_snapshot_to_documents(snapshot: LibrarySnapshot) -> list[RAGDocument]:
    """
    Generic conversion for any standard library snapshot
    into RF-RAG documents.
    """
    documents: list[RAGDocument] = []

    for keyword in snapshot.keywords:
        doc_id = f"{snapshot.library.lower()}::{keyword['name'].lower()}"
        content = f"{keyword['name']}\n{keyword.get('documentation', '')}"

        documents.append(
            RAGDocument(
                id=doc_id,
                type="keyword",
                source=snapshot.library,
                content=content,
                metadata={
                    "library": snapshot.library,
                    "rf_version": snapshot.rf_version,
                    "arguments": keyword.get("arguments", []),
                },
            )
        )

    return documents
