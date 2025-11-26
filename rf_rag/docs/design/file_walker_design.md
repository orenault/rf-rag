
# RF-RAG – File Walker Design (US 27)

## Status
**Version:** v0.2.0  
**User Story:** #27  
**State:** TODO → Ready for Implementation  

---

# 1. Goal

Design the *File Walker* module responsible for discovering all Robot Framework–related files in a workspace.

This module will:
- Recursively traverse a directory tree
- Detect relevant file types:
  - `.robot`
  - `.resource`
  - Python libraries (`.py`)
- Produce a structured list of discovered files
- Ignore excluded paths (configurable later)
- Feed these paths to higher-level modules (parsers, indexers)

No parsing is done here — the file walker *only discovers files*.

---

# 2. Inputs & Outputs

## 2.1 Inputs
| Name | Type | Description |
|------|------|-------------|
| base_path | `Path` or `str` | Directory to scan |
| file_types | List[str] | Optional override; default = [".robot",".resource",".py"] |
| exclude_dirs | List[str] | Optional list of folder names to skip |

---

## 2.2 Output
A Python dataclass-like structure:

```python
FileScanResult = dict[str, list[Path]]
```

Example:

```python
{
    "robot": [
        Path("tests/login.robot"),
        Path("suites/smoke.robot"),
    ],
    "resource": [
        Path("resources/Common.resource"),
    ],
    "python": [
        Path("libraries/MyLibrary.py"),
    ]
}
```

---

# 3. Behaviour Rules

1. Must recursively scan using `os.walk` or `Path.rglob`.
2. Must normalize all paths to absolute paths.
3. Hidden folders (`.*`) must be ignored by default.
4. `.venv/` and `node_modules/` must *always* be ignored.
5. Detection must be *extension-based only*.
6. No parsing, no validation, no file content reading.

---

# 4. Internal Architecture

```
rf_rag/
  fs/
    file_walker.py   ← implementation (US 28)
    __init__.py
```

The `file_walker.py` module will implement:

```python
def scan_workspace(
    base_path: Path,
    file_types: dict[str, list[str]] | None = None,
    exclude_dirs: list[str] | None = None,
) -> dict[str, list[Path]]:
    ...
```

### Default file type mapping:

```python
DEFAULT_TYPES = {
    "robot": [".robot"],
    "resource": [".resource"],
    "python": [".py"],
}
```

---

# 5. Future Extensions
These are **explicitly NOT part of v0.2.0**, but must be considered:

- Configurable ignore patterns (like `.gitignore`)
- Workspace-level configuration via TOML
- Per-project settings
- Hot reload (FS events)
- Filtering per-library or per-suite
- Integration with RF library introspection

---

# 6. Definition of Done (DoD)

The design document is DONE when:

- [x] The **Markdown document exists**  
- [x] It clearly defines architecture, inputs, outputs, constraints  
- [x] It is committed under:  
  `rf_rag/docs/design/file_walker.md`  
- [x] It unambiguously allows implementing US 28–31  
- [x] It does not require code implementation at this stage  

---

# 7. File to Include in v0.2.0
Place this file here:

```
rf_rag/docs/design/file_walker.md
```

