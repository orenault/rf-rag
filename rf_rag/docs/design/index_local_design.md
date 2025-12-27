# Endpoint /index/local – Design Specification

## Overview

The `/index/local` endpoint triggers a **local indexing pipeline** for a Robot Framework workspace.
Its purpose is to transform workspace metadata into **RAG-ready documents** (keywords and test cases)
and return a structured summary of what has been indexed.

This endpoint is **synchronous**, intended for:
- local usage
- CI validation
- debugging / development workflows

It does **not** persist data into a vector store (Chroma, FAISS, etc.).
Persistence is explicitly out of scope for v0.2.

---

## Endpoint Definition

### HTTP Method
`GET`

### Path
`/index/local`

### Query Parameters

| Name | Type | Required | Description |
|-----|------|----------|-------------|
| `root` | string (path) | no | Root directory of the Robot Framework workspace. Defaults to `.` |

---

## High-Level Flow

1. Resolve workspace root
2. Build workspace metadata
3. Generate keyword documents
4. Generate test case documents
5. Return indexing summary

Workspace
↓
Metadata Builder
↓
WorkspaceMetadata
↓
Indexing Pipeline
├─ Keyword Documents
└─ Test Case Documents
↓
JSON Summary Response


---

## Internal Components Used

### Metadata
- `build_workspace_metadata(root: Path) -> WorkspaceMetadata`

### Indexing Pipeline
- `build_keyword_documents(metadata)`
- `build_testcase_documents(metadata)`

### Document Models
Defined in `rf_rag.index.documents`:
- `KeywordDocument`
- `TestCaseDocument`

---

## Response Format

### HTTP 200 – Success

```json
{
  "root": "/absolute/path/to/workspace",
  "keywords": {
    "count": 12
  },
  "testcases": {
    "count": 5
  }
}

Field Semantics
Field	Description
root	Absolute path of the indexed workspace
keywords.count	Number of keyword documents generated
testcases.count	Number of test case documents generated
Error Handling
Condition	Status	Notes
Workspace does not exist	400	Invalid root path
Unexpected exception	500	Internal server error
Design Constraints

No persistence layer

No async background tasks

No dependency on external vector DB

Deterministic output for unit testing

Testability

This endpoint is fully testable with:

a temporary workspace

static Robot / Resource files

deterministic document counts

Unit tests validate:

HTTP status

document counts

correct handling of root parameter

Non-Goals (v0.2)

Chunking strategies

Embedding generation

Incremental indexing

Partial workspace indexing

Versioning

Introduced in v0.2

Backward-compatible by design