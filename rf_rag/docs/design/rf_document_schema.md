# RF-RAG v0.2.0 – RF Document Schema & Indexing Pipeline

## 1. Scope

This document covers US 49–52:

- **US 49 – Design RF document schema**
- **US 50 – Implement indexing for keywords**
- **US 51 – Implement indexing for tests**
- **US 52 – Unit tests for the indexing pipeline**

The goal is to define an **in-memory RAG document schema** and a small pipeline
to turn the `WorkspaceMetadata` graph into a list of `RFDocument` instances.

Persisting these documents to a vector store (e.g. Chroma) is *out of scope*
for v0.2.0 and is handled later (US 62–64).

---

## 2. RFDocument schema

Defined in `rf_rag.index.documents`:

```python
@dataclass
class RFDocument:
    id: str                 # e.g. "kw:py:MyLib.Kw1" or "tc:suite:Login.Valid"
    kind: str               # "keyword" | "test"
    name: str               # keyword or test name
    container: str          # library class, resource stem, or suite name
    path: Path              # source file path
    lineno: int             # 1-based line number
    documentation: str | None
    metadata: dict[str, Any]

Convenience property:

@property
def text(self) -> str:
    """Plain text used for embeddings.

    v0.2.0: `name + "\n\n" + documentation` if documentation is present,
    otherwise just `name`.
    """

This schema is deliberately small in v0.2.0 and can be extended later
with extra fields (tags, owners, etc.) without breaking existing code.
