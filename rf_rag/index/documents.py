from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import List, Optional, Any, Dict

from .metadata import WorkspaceMetadata, KeywordMeta, TestCaseMeta


# ======================================================================
# DOCUMENT MODELS
# ======================================================================

@dataclass
class KeywordDocument:
    """Indexable document representing a keyword.

    Backwards-compatible fields: tests instantiate with `id`, `content`, `metadata`.
    Other builders may use `name` and `source`.
    """
    id: Optional[str] = None
    name: Optional[str] = None
    content: str = ""
    metadata: Optional[Dict[str, Any]] = None
    source: Optional[Path] = None

    # US-106: optional embedding (non-breaking)
    embedding: list[float] | None = None

    def with_embedding(self, vector: list[float]) -> "KeywordDocument":
        return replace(self, embedding=vector)


@dataclass
class TestCaseDocument:
    """Indexable document representing a test case."""
    name: str       # REQUIRED by tests
    content: str
    source: Path
    embedding: list[float] | None = None
    metadata: Optional[Dict[str, Any]] = None

    def with_embedding(self, vector: list[float]) -> "TestCaseDocument":
        return replace(self, embedding=vector)


def document_record(
    doc: KeywordDocument | TestCaseDocument, workspace: Path | None
) -> tuple[str, dict]:
    """Build the same public identity and metadata for both search modes."""
    kind = "keyword" if isinstance(doc, KeywordDocument) else "testcase"
    name = doc.name or getattr(doc, "id", None)
    source = str(doc.source) if doc.source else ""
    metadata = {k: v for k, v in (doc.metadata or {}).items() if v is not None}
    metadata.update(type=kind, name=name, source=source)
    if workspace is not None:
        metadata["workspace"] = str(workspace)
    identity = [str(workspace), kind, source, metadata.get("parent"), name]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest(), metadata


# ======================================================================
# BUILD KEYWORD DOCUMENTS
# ======================================================================

def build_keyword_documents(meta: WorkspaceMetadata) -> List[KeywordDocument]:
    """
    Convert the KeywordMeta list inside WorkspaceMetadata into KeywordDocuments.
    """
    docs: List[KeywordDocument] = []

    for kw in meta.keywords:
        # kw is KeywordMeta
        text_parts = [
            f"Keyword: {kw.name}",
            f"Kind: {kw.kind}",
            f"Parent: {kw.parent}",
        ]
        if kw.documentation:
            text_parts.append(f"Documentation: {kw.documentation}")

        content = "\n".join(text_parts)

        docs.append(
            KeywordDocument(
                id=kw.name,
                name=kw.name,
                content=content,
                metadata={
                    "kind": kw.kind,
                    "parent": kw.parent,
                    "documentation": kw.documentation,
                },
                source=kw.source,
            )
        )

    return docs


# ======================================================================
# BUILD TEST CASE DOCUMENTS
# ======================================================================

def build_testcase_documents(meta: WorkspaceMetadata) -> List[TestCaseDocument]:
    """
    Convert the TestCaseMeta list inside WorkspaceMetadata into TestCaseDocuments.
    """
    docs: List[TestCaseDocument] = []

    for tc in meta.tests:     # REQUIRE: meta.tests exists → OK dans metadata.py
        text_parts = [
            f"Test Case: {tc.name}",
            f"Suite: {tc.suite}",
        ]
        if tc.documentation:
            text_parts.append(f"Documentation: {tc.documentation}")

        content = "\n".join(text_parts)

        docs.append(
            TestCaseDocument(
                name=tc.name,
                content=content,
                source=tc.source,
                metadata={"suite": tc.suite, "documentation": tc.documentation},
            )
        )

    return docs
