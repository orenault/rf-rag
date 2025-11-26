# RF-RAG — `.resource` Parser Design (US 38–41)

## Version
- **Target RF‑RAG Version:** v0.2.0  
- **User Stories covered in this design:**  
  - #38 Design `.resource` parser  
  - #39 Implement `.resource` keyword parsing  
  - #40 Handle imports in `.resource`  
  - #41 Unit tests: `.resource` parser  

Status: **Design READY** (implementation & tests will follow this spec).

---

## 1. Goal

Provide a **lightweight, English-only parser for Robot Framework `.resource` files**.

The parser must:

- Work on plain text `.resource` files
- Extract:
  - Resource file name
  - Keywords defined in the file (names + line numbers)
  - Settings (at least `Resource` & `Library` imports)
  - Explicit lists of:
    - Imported resource files
    - Imported Python/Remote libraries
- Be **pure Python**, with **no runtime dependency on Robot Framework**
- Fit into the same parsing family as the existing `.robot` parser

This module targets **project-specific “custom” resources** first.  
Support for **standard RF libraries & bundled resources** will be added by higher-level catalog logic in later versions (v0.3+).

---

## 2. Scope & Limitations (v0.2.0)

### In Scope

- English section headers only:
  - `*** Settings ***`
  - `*** Keywords ***`
  - `*** Variables ***` (parsed but not structured in detail yet)
- Space-separated table syntax (no pipe tables)
- Extraction of:
  - Keyword definitions (name + line number)
  - Settings rows (key + joined value string)
  - Resource imports from `Resource` setting
  - Library imports from `Library` setting
- Line numbers for keywords (1‑based)

### Out of Scope (v0.2.0)

To keep the MVP small and robust:

- Localised headers (non‑English)  
- Pipe table syntax (`| *** Settings *** |`)  
- Parsing of variables / documentation / tags in a structured way  
- Validation of RF syntax (we assume the file is syntactically valid RF)  
- Recursive resolution of imported resources & libraries  
  - We **only list** what is imported; graph resolution is done by a higher layer.
- Detection of keywords coming from imported libraries  
  - That will be done by:
    - Python library discovery (`python_libs` module)
    - Standard‑library/catalog module (future US)

These limitations must be documented (e.g. in `docs/limitations.md`) but are acceptable for v0.2.0.

---

## 3. Data Model

We introduce a dedicated `ResourceFile` dataclass.

```python
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Optional


@dataclass
class ResourceKeyword:
    name: str
    lineno: int
    documentation: Optional[str] = None


@dataclass
class ResourceFile:
    path: Path
    name: str
    keywords: List[ResourceKeyword] = field(default_factory=list)
    settings: Dict[str, List[str]] = field(default_factory=dict)
    resources: List[str] = field(default_factory=list)  # other .resource or .robot files
    libraries: List[str] = field(default_factory=list)  # Library imports (Python/Remote/etc.)
```

Notes:

- `name` will be `path.stem` (without extension), consistent with `.robot` parser.
- The `settings` dict stores *raw* values; higher-level components will interpret them later.
- `resources` and `libraries` are **raw strings** exactly as written (relative paths / names).

---

## 4. Parser API

### 4.1 Public function

```python
def parse_resource_file(path: Path) -> ResourceFile:
    ...
```

Responsibilities:

- Read the file from disk (UTF‑8, `errors="ignore"`)
- Walk through lines and maintain a **current section**
- Fill the `ResourceFile` datamodel accordingly
- Be tolerant:
  - Ignore unknown sections
  - Ignore comments and empty lines
  - Never crash on weird but harmless formatting

---

## 5. Section Handling

We reuse the same logic as for `.robot` parser:

```python
SECTION_RE = re.compile(r"^\*{3}\s*(.+?)\s*\*{3}$")
ROW_SPLIT_RE = re.compile(r"\s{2,}|\t+")
```

### 5.1 Section detection

```python
def _detect_section(line: str) -> str | None:
    stripped = line.strip()
    if not stripped:
        return None

    m = SECTION_RE.match(stripped)
    if not m:
        return None

    name = m.group(1).strip().lower()
    if name == "settings":
        return "settings"
    if name == "keywords":
        return "keywords"
    if name == "variables":
        return "variables"
    return None
```

The parser will **ignore** all unknown sections.

---

### 5.2 Row splitting

Same splitter as the `.robot` parser:

```python
def _split_row(line: str) -> list[str]:
    line = line.rstrip()
    if not line:
        return []
    # Split on 2+ spaces or on tabs
    return [cell for cell in ROW_SPLIT_RE.split(line) if cell]
```

This ensures that:

- `Resource    A.resource` → `["Resource", "A.resource"]`
- `Library    Collections` → `["Library", "Collections"]`

---

## 6. Behaviour per Section

### 6.1 Settings section (`*** Settings ***`)

For each non-empty, non-comment line:

1. Split into cells: `cells = _split_row(line)`
2. `key = cells[0]`
3. `value = " ".join(cells[1:])` (may be empty)
4. Append to `settings[key]`

Additional extraction:

- If `key.lower() == "resource"` and `value` is non-empty:  
  → append `value` to `resources`
- If `key.lower() == "library"` and `value` is non-empty:  
  → append `value` to `libraries`

We intentionally keep the **raw string** (path or library name).

### 6.2 Keywords section (`*** Keywords ***`)

A new keyword is created when:

- We are in `keywords` section
- The first cell is non-empty
- And the first non-whitespace char of the *original line* is not `#`

In practice:

```python
if current_section == "keywords":
    if first and not raw_line.lstrip().startswith("#"):
        resource.keywords.append(
            ResourceKeyword(name=first, lineno=idx)
        )
```

All indented following lines are ignored for v0.2.0; they are part of the keyword body but not parsed.

### 6.3 Variables section (`*** Variables ***`)

For v0.2.0:

- We **do not** store variables structurally.
- We simply parse settings-like rows and drop them.
- Tests will ensure that the presence of a Variables section does not break the parser.

---

## 7. Error Handling

- File missing → `FileNotFoundError`
- Read errors → propagate the underlying exception
- Empty file → valid `ResourceFile` with empty lists
- Unknown section names → ignored (no crash)

---

## 8. Interaction with other modules

- The **File Walker** (US 27–28) will discover `.resource` files and supply them to:
  - `parse_resource_file(path)`
- The **Python library discovery** (US 30–31) will handle RF Python libraries detected from:
  - `.py` files (custom libraries)
- A future **Standard Library Catalog** (v0.3+) will map:
  - `Library    Collections` → known RF core library
  - `Library    OperatingSystem` → etc.

The resource parser is deliberately neutral: it just says:

> “This resource imports `Collections` and `A.resource`”

How those strings are resolved to concrete artifacts is the responsibility of higher-level components.

---

## 9. Files to Create

### 9.1 Parser module

`rf_rag/parser/resource_parser.py`

- Implements:
  - `ResourceKeyword`
  - `ResourceFile`
  - `parse_resource_file(path: Path) -> ResourceFile`
- Reuses helper regexes (they can be copy‑pasted from `robot_parser.py` for v0.2.0; refactoring into a shared helper module can be a later US).

### 9.2 Package init update

`rf_rag/parser/__init__.py`

- Must export:
  - `ResourceFile`
  - `ResourceKeyword`
  - `parse_resource_file`

(alongside the existing `.robot` parsing exports).

### 9.3 Tests

- `tests/unit/test_resource_parser_basic.py`
  - Basic parsing of:
    - Settings (Resource & Library)
    - Keywords
    - Variables section present but ignored
- `tests/unit/test_resource_parser_edge_cases.py`
  - Examples with:
    - Extra spaces around headers
    - Comments / empty lines
    - Multiple imports
- `tests/functionnal/test_resource_parser_functional.py`
  - Functional test:
    - Create a `.resource` file containing settings + keywords
    - Ensure the parser produces the expected lists
    - Test executable:
      - via `pytest`
      - via `python test_resource_parser_functional.py`

---

## 10. Definition of Done (DoD) for US 38–41

- **US 38 – Design `.resource` parser**
  - [x] This design document exists in `rf_rag/docs/design/resource_parser.md`
  - [x] Data model, sections and behaviours are clearly specified

- **US 39 – Implement `.resource` keyword parsing**
  - [ ] `resource_parser.py` created with `ResourceFile`, `ResourceKeyword`
  - [ ] `parse_resource_file` extracts keyword names + line numbers

- **US 40 – Handle imports in `.resource`**
  - [ ] `parse_resource_file` collects:
    - `resources` from `Resource` settings
    - `libraries` from `Library` settings

- **US 41 – Unit tests: `.resource` parser**
  - [ ] Unit test modules implemented as described
  - [ ] All tests pass:
    - `uv run pytest`
  - [ ] At least one functional test can be run:
    - `uv run pytest tests/functionnal/test_resource_parser_functional.py`
    - `python tests/functionnal/test_resource_parser_functional.py`

Global DoD reminders (project‑wide):

- Design, implementation and tests must stay aligned.
- Functional tests must be executable **both** via `pytest` and via direct `python` execution.

---
