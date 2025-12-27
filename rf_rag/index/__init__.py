"""Indexing package: metadata models, builder and document generation."""

from .metadata import (
    KeywordMeta,
    TestCaseMeta,
    WorkspaceMetadata,
)

from .metadata_builder import build_workspace_metadata
from .documents import (
    KeywordDocument,
    TestCaseDocument,
    build_keyword_documents,
    build_testcase_documents,
)

__all__ = [
    # metadata
    "KeywordMeta",
    "TestCaseMeta",
    "WorkspaceMetadata",
    # builder
    "build_workspace_metadata",
    # documents
    "KeywordDocument",
    "TestCaseDocument",
    "build_keyword_documents",
    "build_testcase_documents",
]
