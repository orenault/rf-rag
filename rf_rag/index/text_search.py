from pathlib import Path

from rf_rag.analysis.graph import Graph
from rf_rag.core.keyword_names import keyword_key
from rf_rag.index.documents import build_keyword_documents, build_testcase_documents, document_record
from rf_rag.index.metadata_builder import build_workspace_metadata


def matches_text(text: str | None, query: str) -> bool:
    """Match literal text in names and documentation, without case sensitivity."""
    return not query or bool(text and query.casefold() in text.casefold())


def search_text(root: Path, query: str, limit: int, doc_type: str | None, *,
                graph: Graph | None = None, installed_only: bool = False) -> list[dict]:
    """Read the selected workspace without opening Chroma or loading a model."""
    workspace = graph.metadata if graph else build_workspace_metadata(root)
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

    if graph and doc_type in (None, "keyword"):
        from rf_rag.analysis.graph import catalog_id

        for lib in graph.catalogs:
            info = graph.availability[lib.name.casefold(), lib.version]
            if installed_only and info["installation"] != "installed":
                continue
            for kw in lib.keywords:
                labels = [kw.name, *(tr.name for tr in kw.translations)]
                docs = [kw.doc, *(tr.doc for tr in kw.translations)]
                if key and any(key == keyword_key(label) for label in labels):
                    match = "exact_name"
                elif key and any(key in keyword_key(label) for label in labels):
                    match = "name"
                elif any(matches_text(doc, query) for doc in docs):
                    match = "documentation"
                else:
                    continue
                metadata = dict(type="keyword", kind="library", name=kw.name, parent=lib.name, availability=info,
                                version=lib.version, origin=lib.origin, source=lib.source, documentation=kw.doc,
                                arguments=list(kw.args), translations=[tr.model_dump() for tr in kw.translations])
                matches[match].append(dict(id=catalog_id(lib, kw.key), metadata=metadata,
                                           content="\n".join(labels + docs), match=match))

    hits = []
    for group in matches.values():
        hits.extend(sorted(group, key=lambda hit: (
            {"reuse": 0, "add_import": 1, "verify_environment": 2, "install_declared": 3,
             "change_version": 4, "add_dependency": 5}.get(
                hit["metadata"].get("availability", {}).get("dependency_action"), 0),
            hit["metadata"].get("origin") == "static",
            hit["metadata"]["name"].casefold(), hit["metadata"]["source"],
        )))
    return hits[:limit]
