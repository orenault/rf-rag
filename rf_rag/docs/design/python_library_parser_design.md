# Python Library Parser — Design Document

## 1. Goals

The Python Library Parser is responsible for:
- Discovering Python modules under user-provided directories.
- Extracting functions and classes that should be exposed as *Robot Framework keywords*.
- Mapping Python callables → RF keyword names.
- Extracting documentation (docstrings).
- Producing a unified metadata structure consumed by the rest of rf-rag.

---

## 2. Functional Requirements

### 2.1 Detect Python Library Files
- Recursively walk directories.
- Select only `.py` files (excluding `__init__.py` unless it contains callable exports).

### 2.2 Identify Exported Keywords
A Python callable becomes an RF keyword if:
- It is a top-level `def`.
- Or a method inside a class that derives from an RF library class.
- Or it is explicitly decorated (future extensions).

### 2.3 Determine the Keyword Name
Mapping rules:
- Replace underscores with spaces.
- Apply title-case unless configured otherwise.
- Example: `def my_function()` → `"My Function"`

### 2.4 Extract Documentation
- Use the callable’s `__doc__` attribute.
- Normalize indentation via `inspect.cleandoc`.
- Extract first sentence as short description.

### 2.5 Error Handling
- Parser must never crash on syntax errors → fallback: skip file and log warning.
- Invalid UTF-8 → attempt latin-1, then skip.

---

## 3. Architecture

rf_rag/
├── discovery/
│ └── python_libs.py # file discovery
├── parser/
│ ├── init.py
│ └── python_parser.py # NEW MODULE


### 3.1 Components

#### A. `PythonLibraryDiscovery`
Responsible for:
- Walking directories
- Returning a list of `.py` files

#### B. `PythonSourceParser`
Uses the `ast` module to extract:
- Functions
- Classes
- Methods
- Docstrings
- Argument specification

#### C. `PythonKwModel`
Returned model:

```python
@dataclass
class PythonKeyword:
    name: str
    source: Path
    lineno: int
    documentation: str | None
    callable_type: Literal["function", "method"]

4. Parsing Logic
4.1 Using ast to find callables

Pseudo-code:

tree = ast.parse(source)

for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef):
        add_keyword(node.name, node.lineno, docstring)
    if isinstance(node, ast.ClassDef):
        for child in node.body:
            if isinstance(child, ast.FunctionDef):
                add_keyword(f"{node.name}.{child.name}", child.lineno, doc)

4.2 Docstring extraction

doc = ast.get_docstring(node)
doc = inspect.cleandoc(doc or "")


5. Output Format

The parser returns:

@dataclass
class PythonLibrary:
    module: str
    path: Path
    keywords: list[PythonKeyword]

6. Non-Goals (v0.2)

No support yet for decorators mapping custom names.

No support for async functions.

No support for type hint validation.

7. Unit Test Strategy
7.1 Required tests

Parsing simple functions

Parsing classes and methods

Parsing mixed classes + functions

Handling missing docstrings

Handling syntax errors without crashing

Handling nested definitions (ignored)

Handling encoding issues

7.2 Example test data
tests/unit/data/python/simple_lib.py
tests/unit/data/python/class_lib.py
tests/unit/data/python/invalid_syntax.py

8. Future Extensions

Decorator support: @keyword("Custom Name")

Detect RF-style arguments

Automatic argument typing

Module import safety sandbox

