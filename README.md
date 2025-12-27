# rf-rag

**rf-rag** is a Python-based indexing and API service for **Robot Framework workspaces**, designed to extract, normalize, and expose metadata (keywords, tests, libraries) for **RAG (Retrieval-Augmented Generation)** and tooling purposes.

The project focuses on:
- Static analysis of Robot Framework assets
- Stable, testable metadata extraction
- Clean API endpoints for downstream consumers (LLMs, search, documentation, QA tools)

---

## 📦 Current version

**v0.2.0**

This version delivers a complete **local indexing pipeline** with API access and full unit test coverage.

---

## 🚀 Features by version

### v0.1.0 (historical)
- File walker
- Basic Robot / Resource parsing
- Python library discovery (decorator-based)

---

### v0.2.0 (current)

#### ✅ Parsing & Discovery
- `.robot` suite parsing
- `.resource` file parsing
- Python library discovery:
  - `@library` decorator
  - `Library` inheritance
  - **`@keyword`-only classes supported**
- Robust documentation extraction (single-line and multiline `...`)
- Consistent keyword normalization

#### ✅ Metadata Model
- Unified workspace metadata
- Typed entities:
  - Keywords
  - Test cases
  - Python libraries
- Stable identifiers and paths

#### ✅ Indexing Pipeline
- Keyword document generation
- Test case document generation
- Ready-for-RAG document format

#### ✅ API Endpoints
| Endpoint | Method | Description |
|--------|-------|-------------|
| `/ping` | GET | Health check |
| `/keywords` | GET | List all detected keywords |
| `/libraries` | GET | List Python RF libraries and their keywords |
| `/tests` | GET | List test cases |
| `/index/local` | POST | Build local index from a workspace |

#### ✅ Tests
- Full unit test coverage
- Functional tests with externalized test data
- No embedded test fixtures
- Stable JSON comparison with dynamic path patching

---

## 🗂 Project structure

```text
rf_rag/
├── api/
│   ├── server.py
│   └── routes/
│       ├── ping.py
│       ├── keywords.py
│       ├── libraries.py
│       ├── routes_tests.py
│       └── index_local.py
├── discovery/
│   └── python_libs.py
├── index/
│   ├── metadata.py
│   ├── metadata_builder.py
│   └── documents.py
├── parsers/
│   ├── robot_parser.py
│   └── resource_parser.py
├── utils/
│   └── file_walker.py
└── config/
    └── settings.py

🧪 Tests

Run all tests:

uv run pytest -vv


Test characteristics:

No embedded test data

All workspaces are copied to tmp_path

Paths are dynamically patched

Deterministic ordering enforced

🔌 API usage
Start the API locally
uv run python -m rf_rag.api.server


Default:

Host: http://localhost:8000

Swagger UI: http://localhost:8000/docs

Example: list keywords
curl "http://localhost:8000/keywords?root=/path/to/workspace"

Example: index a workspace
curl -X POST "http://localhost:8000/index/local?root=/path/to/workspace"

📐 Design principles

Source of truth = code

Design docs are descriptive, not prescriptive

No implicit Robot Framework execution

Static analysis only

Predictable outputs (sorting enforced)

🔖 Versioning strategy

Semantic-ish versioning: vMAJOR.MINOR.PATCH

MINOR increments for new capabilities

PATCH increments for bugfixes only

Git tags used for releases

🏁 Roadmap (next)
v0.3.0 (planned)

Chroma / vector DB integration

Embedding pipeline

RAG query endpoints

Incremental indexing


## CLI

### Install (dev)

From the repository root:

```bash
uv pip install -e .
This installs the rf-rag command in your current environment.

Start the API server
bash
Copier le code
rf-rag serve
By default the server listens on:

http://127.0.0.1:8000

Notes (Windows)
rf-rag is a console script installed in the active environment (venv).

If the command is not found, make sure:

your venv is activated (or you use uv run ...)

the project is installed: uv pip install -e .


rf-rag  menu
This opens the RF-RAG interactive menu (if enabled in the CLI entrypoint).