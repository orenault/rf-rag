# Changelog
All notable changes to this project will be documented in this file.

The format is based on **Keep a Changelog**  
and this project adheres to **Semantic Versioning (SemVer)**.

---

## [0.7.0]

### Added
- Direct Python workspace analysis and an offline, paginated terminal browser.
- Searchable graph focus, library filters and paged results, call sites and usage lists.
- Language picker and confirmed shutdown for the standalone web server only.
- Local web explorer with a packaged demo, EN/FR/DE interface and source-level diagnostics.
- Interactive offline Mermaid graph with clickable calls, history, depth and direction filters, zoom and export.
- Project statistics and library usage by version, separate from Chroma and the standard library list.
- Preview and confirm imports from local files, folders, ZIP, public GitHub and GitLab repositories or HTTPS.
- Per-call migration findings and JSON/CSV reports with an optional CI failure on incompatible calls.
- Versioned JSON imports for arbitrary libraries, Libdoc argument support and explicit keyword translations.
- Scoped static graph, reverse usage paths, impact comparison and call-sequence similarity.
- Local Gherkin inventory and selected French and German RF syntax.
- Catalog CLI, opt-in text search over library versions, new context and diagnostic endpoints.
- In-process RF analysis keywords and a Windows/Linux test workflow.

### Notes
- Catalog snapshots are separate from Chroma. They do not require a model or Robot Framework.
- Version impact and similarity are static review aids, not runtime compatibility guarantees.
- See the [0.7 guide](rf_rag/docs/design/v0.7.md) for limitations and the demo.

## [0.6.0]

### Added
- Explicitly enabled workspace indexers via the `rf_rag.plugins` entry-point group.
- Plugin contributions to keyword and test inventories, text search, direct keyword context and optional vector indexing.
- An in-process Robot Framework library and two acceptance suites covering indexing, search and direct context.
- An isolated acceptance runner with optional local MiniLM coverage and HTML reports.

### Notes
- No plugins are enabled by default. Enable only trusted installed code.
- Robot Framework is confined to the optional `acceptance` dependency group.
- Re-index each affected workspace after changing plugins to remove stale vectors.

## [0.5.0]

### Added
- Optional TOML configuration with environment overrides and a sample file.
- English, French and German CLI messages with English fallback.
- Persistent mouse and keyboard menu with a live dashboard, indexing progress and search.
- `rf-rag config`, `stats`, `index local` and `index url`.
- Explicit public HTTPS RF file and ZIP imports via `POST /index/url`.
- Optional Chroma persistence and live vector counts via `GET /stats?index=true`.
- Optional indexing progress streams; the default response remains JSON.

### Notes
- Chroma remains in memory unless a directory is configured.
- The LLM settings are descriptive only. No LLM is called.
- The API serves HTTP only. Keep it local and use trusted sources.

## [0.4.1]

### Added
- Offline semantic search over local keywords and test cases, using MiniLM
  ONNX and an in-memory Chroma index. The model is installed explicitly via
  `rf-rag prepare-model --download` or `--archive`.
- Text search by name or documentation without a model or pre-indexing.
- A CLI connected to the search API, with per-query limits and document filters.
- Configurable server result limits and an optional maximum vector distance.

### Fixed
- Static direct keyword calls are now available through `/context/keyword`.
- Exact keyword names take priority within the permitted distance.
- Local index updates remove stale documents for the selected workspace.
- The package, API, `/ping` and CLI report the same version.
- Offline tests isolate Chroma, verify real-model results when available,
  and avoid leaving a server running on Windows.

### Limitations
- Reindex after restarting the server. The library snapshots are examples,
  not a complete pre-built search index.

## [0.4.0]

- Introduced the initial embedding pipelines, search API, dependency graph,
  keyword context and CLI. The original tag is retained for reference.

## [0.3.0] – 2025-12-29

- Added the library registry, sample snapshots and the `/stats` endpoint.

## [0.2.0] – 2025-12-29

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
