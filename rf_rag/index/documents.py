from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .metadata import WorkspaceMetadata, KeywordMeta, TestCaseMeta


# ======================================================================
# DOCUMENT MODELS
# ======================================================================

@dataclass
class KeywordDocument:
    """Indexable document representing a keyword."""
    name: str       # REQUIRED by tests
    content: str
    source: Path


@dataclass
class TestCaseDocument:
    """Indexable document representing a test case."""
    name: str       # REQUIRED by tests
    content: str
    source: Path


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
                name=kw.name,
                content=content,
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
            )
        )

    return docs
