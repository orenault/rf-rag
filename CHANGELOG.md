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
