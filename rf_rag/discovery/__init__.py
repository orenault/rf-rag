"""
Discovery layer for RF-RAG.

This package contains modules that detect:
- Robot Framework Python libraries
- Robot Framework resource files (future US)
- Other discoverable project assets
"""

from .python_libs import discover_python_libraries

__all__ = ["discover_python_libraries"]
