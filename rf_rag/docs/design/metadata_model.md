# RF-RAG v0.2.0 – Metadata Model & Builder

## 1. Goals

US 46–48 define a lightweight metadata graph for the RF-RAG workspace:

- **US 46 – Design metadata model**
  - Unified representation for:
    - Python RF libraries
    - Keywords (Python / Resource / Robot)
    - Robot test cases
- **US 47 – Implement metadata building**
  - Single entry point: `build_workspace_metadata(root: Path)`.
  - Read-only: never imports user code, never touches external services.
- **US 48 – Unit tests**
  - Validate correctness on synthetic workspaces
  - Ensure robustness (broken files, missing sections, etc.)

This metadata is the **bridge** between low-level parsers (file walker, Robot/Resource/Python parsers)
and the RAG indexing pipeline (US 49–52 & 62–64).

---

## 2. Data model

All models live in `rf_rag.index.metadata`.

### 2.1. KeywordMeta

```python
@dataclass
class KeywordMeta:
    id: str                     # e.g. "py:MyLib.kw1", "res:Common.MyKW"
    name: str                   # keyword name
    source_type: str            # "python" | "resource" | "robot"
    container: str              # library class name, resource stem, or suite name
    path: Path                  # file path
    lineno: int                 # 1-based line number
    documentation: str | None   # keyword doc, if available

2.2. TestCaseMeta
@dataclass
class TestCaseMeta:
    id: str                     # e.g. "suite:LoginSuite.Valid Login"
    name: str
    suite_name: str             # RobotSuite.name
    path: Path                  # .robot file
    lineno: int
    documentation: str | None

2.3. LibraryMeta
@dataclass
class LibraryMeta:
    path: Path
    class_name: str
    library_name: str
    keywords: list[KeywordMeta]
    documentation: str | None


Here keywords contains only the keywords defined in that class
(public methods after the Python library parser heuristics).

2.4. WorkspaceMetadata
@dataclass
class WorkspaceMetadata:
    root: Path
    libraries: list[LibraryMeta]
    keywords: list[KeywordMeta]
    tests: list[TestCaseMeta]


This is the central in-memory metadata graph for a workspace.

3. Identifier strategy

We use simple, human-readable identifiers:

Keywords:

Python library: py:<ClassName>.<KeywordName>

Resource file: res:<ResourceStem>.<KeywordName>

Robot suite keyword: suite:<SuiteName>.<KeywordName>

Test cases:

suite:<SuiteName>.<TestName>

This is enough for v0.2.0 and can later be evolved into stronger,
hash-based IDs if needed.

4. Metadata builder

Entry point:

def build_workspace_metadata(root: Path) -> WorkspaceMetadata:
    ...

4.1. Workflow

Scan workspace with scan_workspace(root):

robot → .robot

resource → .resource

python → .py

Discover Python libraries via discover_python_libraries(python_files):

Build one LibraryMeta per library class.

Convert each PythonKeyword into KeywordMeta(source_type="python").

Append to WorkspaceMetadata.libraries and .keywords.

Parse Robot suites via parse_robot_file(path):

For each RobotTestCase, build TestCaseMeta.

For each RobotKeyword, build KeywordMeta(source_type="robot").

Parse Resource files via parse_resource_file(path):

For each ResourceKeyword, build KeywordMeta(source_type="resource").

Return WorkspaceMetadata.

4.2. Robustness

If a file cannot be read or parsed, it is silently skipped by the metadata builder.

The underlying parsers are already covered by their own unit tests.

5. Unit tests (US 48)

Dedicated file: tests/unit/test_metadata_builder.py

Uses tmp_path to generate a synthetic workspace:

1 Python RF library with two keywords

1 Robot suite with 2 tests + 1 keyword

1 Resource file with 1 keyword

Calls build_workspace_metadata(tmp_path) and validates:

Counts of libraries / keywords / tests

Presence and structure of some identifiers (e.g. "py:MyLib.Kw1")

These tests ensure the whole metadata path is wired correctly
across file walker, parsers, and the new metadata builder.