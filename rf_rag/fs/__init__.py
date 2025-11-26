"""
Filesystem module for RF-RAG v0.2.0.

Exposes:
- scan_workspace : recursive file discovery
"""

from .file_walker import scan_workspace, DEFAULT_TYPES, DEFAULT_EXCLUDES

__all__ = [
    "scan_workspace",
    "DEFAULT_TYPES",
    "DEFAULT_EXCLUDES",
]
