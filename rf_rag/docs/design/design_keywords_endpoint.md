# Design — Endpoint /keywords (v0.2.0)

## 1. Goal

Expose all discovered Robot Framework keywords through a REST API endpoint:

GET /keywords

python
Copier le code

The endpoint must return a **JSON array of keyword entries** with:

- keyword name
- originating file (suite/resource/python library)
- parent object (suite name / resource file / Python class)
- type / kind (suite_kw, resource_kw, python_kw…)
- documentation (if available)
- line number (optional but recommended)

## 2. Input

The endpoint operates on the **indexing pipeline output**, i.e. a `WorkspaceMetadata` instance created by:

```python
from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.documents import (
    build_keyword_documents,
)
Internally, keywords are represented as:

python
Copier le code
@dataclass
class KeywordMeta:
    name: str
    kind: str         # suite_kw / resource_kw / python_kw
    parent: str       # suite name / resource file / Python library
    documentation: str | None
    path: Path
    lineno: int
3. Output Schema
The /keywords endpoint returns:

json
Copier le code
[
  {
    "name": "My Keyword",
    "kind": "resource_kw",
    "parent": "common.resource",
    "path": "path/to/common.resource",
    "lineno": 10,
    "documentation": "keyword documentation…"
  }
]
Output field definitions
Field	Type	Description
name	string	Keyword name
kind	string	One of: suite_kw, resource_kw, python_kw
parent	string	Containing suite/resource/class
path	string	Absolute path on disk
lineno	integer	Line number in file (1-based)
documentation	string?	Keyword documentation (if any)

4. API Contract
Request
bash
Copier le code
GET /keywords
Parameters (optional):

Query parameter	Purpose
parent=	filter by parent object (suite/resource/python class)
kind=	filter by kind of keyword
name=	substring filter

Response codes
Code	Meaning
200	OK — valid JSON array
500	internal error

This endpoint never returns 404 (list is empty if no keywords exist).

5. Endpoint Logic
Step 1 — build metadata
If not already built at startup:

python
Copier le code
meta = build_workspace_metadata(settings.workspace)
Step 2 — convert metadata → documents
python
Copier le code
docs = build_keyword_documents(meta)
This gives a list of:

python
Copier le code
@dataclass
class KeywordDocument:
    name: str
    kind: str
    parent: str
    documentation: str | None
    path: Path
    lineno: int
    content: str  # RAG enrichment (not exposed in REST)
Step 3 — apply filters (if query params)
Filtering should be done in Python:

python
Copier le code
results = docs

if kind:
    results = [d for d in results if d.kind == kind]

if parent:
    results = [d for d in results if d.parent == parent]

if name:
    results = [d for d in results if name.lower() in d.name.lower()]
Step 4 — return JSON-serializable payload
python
Copier le code
return [
    {
        "name": d.name,
        "kind": d.kind,
        "parent": d.parent,
        "path": str(d.path),
        "lineno": d.lineno,
        "documentation": d.documentation,
    }
    for d in results
]
6. FastAPI Implementation Skeleton
python
Copier le code
from fastapi import APIRouter, Query
from rf_rag.index.metadata_builder import build_workspace_metadata
from rf_rag.index.documents import build_keyword_documents
from rf_rag.config import settings

router = APIRouter()

# Pre-load index at startup
META = build_workspace_metadata(settings.workspace)
KEYWORD_DOCS = build_keyword_documents(META)

@router.get("/keywords")
def get_keywords(
    kind: str | None = Query(None),
    parent: str | None = Query(None),
    name: str | None = Query(None),
):
    results = KEYWORD_DOCS

    if kind:
        results = [d for d in results if d.kind == kind]

    if parent:
        results = [d for d in results if d.parent == parent]

    if name:
        results = [d for d in results if name.lower() in d.name.lower()]

    return [
        {
            "name": d.name,
            "kind": d.kind,
            "parent": d.parent,
            "path": str(d.path),
            "lineno": d.lineno,
            "documentation": d.documentation,
        }
        for d in results
    ]
7. Unit Tests — /keywords
Tests must:

use a tmp workspace

copy fixtures from tests/unit/data/keywords/…

build metadata

test filtering and output shape

Example structure:

swift
Copier le code
tests/unit/data/keywords/
 ├─ suite.robot
 ├─ common.resource
 └─ lib.py
Cases to cover
Case	Expected result
GET /keywords	full list
filter by kind=resource_kw	returns only resource keywords
filter by parent	returns only children of given suite/resource/class
filter by name substring	applies case-insensitive match
empty workspace	returns []