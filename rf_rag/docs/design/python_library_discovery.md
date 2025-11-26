# RF-RAG — Python Library Discovery Design (US 30)

## Version
**Target Version:** v0.2.0  
**User Story:** #30  
**Status:** Design Document — COMPLETE  

---

# 1. Purpose

Design the **Python Library Discovery module** for RF‑RAG.  
Its job: detect Python Robot Framework libraries in a workspace.

This aligns with:
- FS file walker (US27–28)
- Parser pipeline (US 32+)
- Indexing pipeline (US 49+)

---

# 2. What counts as a Python RF Library?

A Python file is considered a Robot Framework library **iff**:

### ✔ Rule 1 — It declares at least one class decorated with `@library`
(from `robot.api.deco import library`)

Example:

```python
from robot.api.deco import library, keyword

@library
class Example:
    @keyword
    def do_something(self):
        ...
```

**This is the ONLY detection rule used in v0.2.0.**

This ensures:
- correctness
- compatibility with RF 5–7
- no false positives
- predictable behaviour

---

# 3. Out of scope (v0.2.0)

These behaviours will **NOT** be implemented in v0.2.0:

❌ detect libraries based on inheritance  
❌ detect modules named `*Library.py`  
❌ load modules dynamically  
❌ detect keywords  
❌ follow imports  
❌ detect multiple library classes per file  
❌ scan Python modules > 1MB (performance guard)

These will be part of v0.3 or later.

---

# 4. Inputs / Outputs

## Inputs

| Name | Type | Description |
|------|-------|-------------|
| `python_files` | list[Path] | List of `.py` files from the FS walker |

## Output

Structured list:

```python
[
    {
        "path": Path("/abs/path/MyLibrary.py"),
        "library_name": "MyLibrary",
        "class_name": "MyLibrary",
    }
]
```

---

# 5. Architecture

```
rf_rag/
  discovery/
    python_libs.py        ← implementation (US 30)
    __init__.py
```

Primary function:

```python
def discover_python_libraries(python_files: list[Path]) -> list[dict]:
    ...
```

---

# 6. Internal Logic (v0.2.0)

1. Read file contents (UTF‑8)
2. Search for:
   ```
   @library
   ```
3. Locate the nearest:
   ```
   class <Name>
   ```
4. Extract:
   - class name
   - library name (= class name)
   - file path

Regexes:

```
@library
```

```
class\s+([A-Za-z_][A-Za-z0-9_]*)
```

---

# 7. Example

File `LoginLibrary.py`:

```python
@library(version="1.0")
class LoginLibrary:
    ...
```

Output:

```python
{
  "path": Path("...LoginLibrary.py"),
  "library_name": "LoginLibrary",
  "class_name": "LoginLibrary",
}
```

---

# 8. Performance Rules (v0.2.0)

- Do not parse files > 1MB
- Use `read_text(errors="ignore")`
- Use compiled regex
- Pure text scanning (no AST, no imports)

---

# 9. Definition of Done (DoD)

For US30, the design is DONE when:

- [x] This file exists in `rf_rag/docs/design/python_library_discovery.md`  
- [x] Behaviour is clearly defined  
- [x] Limitations are explicitly listed  
- [x] Inputs/outputs are unambiguous  
- [x] Architecture allows implementing US30–31 smoothly  

---

# 10. File location

```
rf_rag/docs/design/python_library_discovery.md
```

