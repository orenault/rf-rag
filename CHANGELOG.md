# Changelog
All notable changes to this project will be documented in this file.

The format is based on **Keep a Changelog**  
and this project adheres to **Semantic Versioning (SemVer)**.

---

## [0.1.0] – 2025-11-23
### Added
- Initial project structure using UV packaging.
- First implementation of the FastAPI server (`rf_rag.api.server`).
- `/ping` endpoint returning `{status, app, version}`.
- Automatic metadata loading from `pyproject.toml`.
- Basic CLI with commands:
  - `rf-rag serve`
  - `rf-rag ping`
- Minimal configuration system (`settings`).
- ChromaDB client singleton (static version).
- Initial test suite:
  - Settings tests
  - Metadata tests
  - CLI smoke test
  - Ping endpoint test
  - Package import test
  - Path validation test
  - Chroma client singleton tests
- `.gitignore` file appropriate for Python, UV, Chroma, VSCode, pytest.
- Release notes file `release_notes_v0.1.md`.

### Notes
- This version is the foundation for future work.
- No indexing, no embeddings, no context endpoints yet.

## [0.2.0] – 2025-XX-XX

### Added
- Full workspace metadata model (keywords, tests, resources, libraries)
- Indexing pipeline for keywords and test cases
- `/keywords` API endpoint
- `/libraries` API endpoint
- `/tests` API endpoint
- `/index/local` API endpoint for local workspace indexing
- CLI command `rf-rag serve` to start the API server
- Interactive RF-RAG CLI menu

### Improved
- Python library discovery (keywords detected even without `@library` decorator)
- Robot Framework keyword documentation extraction (multi-line, strict rules)
- Consistent metadata propagation across API, indexing and RAG pipeline

### Tests
- Unit tests for metadata builder
- Unit tests for indexing pipeline
- Unit tests for all API endpoints
- Functional tests using real workspaces

### Notes
- v0.2.0 marks the first complete and test-covered indexing + API layer
- This version is suitable as a stable base for RAG embedding and vector storage