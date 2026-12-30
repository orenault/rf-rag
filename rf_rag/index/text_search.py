from pathlib import Path

from rf_rag.core.keyword_names import keyword_key
from rf_rag.index.documents import build_keyword_documents, build_testcase_documents, document_record
from rf_rag.index.metadata_builder import build_workspace_metadata


def matches_text(text: str | None, query: str) -> bool:
    """Match literal text in names and documentation, without case sensitivity."""
    return not query or bool(text and query.casefold() in text.casefold())


def search_text(root: Path, query: str, limit: int, doc_type: str | None) -> list[dict]:
    """Read the selected workspace without opening Chroma or loading a model."""
    workspace = build_workspace_metadata(root)
    documents = []
    if doc_type in (None, "keyword"):
        documents.extend(build_keyword_documents(workspace))
    if doc_type in (None, "testcase"):
        documents.extend(build_testcase_documents(workspace))

    key = keyword_key(query)
    matches = {"exact_name": [], "name": [], "documentation": []}
    for doc in documents:
        name = doc.name or ""
        name_key = keyword_key(name)
        if key and key == name_key:
            match = "exact_name"
        elif (key and key in name_key) or matches_text(name, query):
            match = "name"
        elif matches_text((doc.metadata or {}).get("documentation"), query):
            match = "documentation"
        else:
            continue
        doc_id, metadata = document_record(doc, workspace.root)
        matches[match].append({
            "id": doc_id, "metadata": metadata, "content": doc.content, "match": match,
        })

    hits = []
    for group in matches.values():
        hits.extend(sorted(group, key=lambda hit: (
            hit["metadata"]["name"].casefold(), hit["metadata"]["source"],
        )))
    return hits[:limit]
