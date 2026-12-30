# RF-RAG 0.4.1

Find reusable Robot Framework keywords and test cases in your own project.
RF-RAG reads `.robot`, `.resource` and supported Python libraries without
running the tests. It exposes the results through a local API and CLI.
It does not generate tests or send project files to an LLM.

## Quick start: no model or index needed

Use Python 3.11+ and uv. From the repository root, install the locked
dependencies once. This step may need internet access or a local package cache.

```powershell
uv sync --frozen
uv run --frozen rf-rag --version
uv run --frozen rf-rag serve --no-reload
```

The server listens on `127.0.0.1:8000` by default. Keep it local: callers
can specify paths on the server. Use only with trusted clients.

In another terminal at the repository root, search the included sample:

```powershell
uv run --frozen rf-rag search "Keyword from resource" --mode text --root "tests/functionnal/data/index_local/workspace" --limit 1
```

The result is `KW1 (res)`, matched by documentation. Replace `--root` with
your own project path. It is relative to the **server's** working directory
unless absolute. Text mode reads the files on each request and ranks exact
names, partial names, then documentation. It needs no Chroma index or model.

## Semantic search with local MiniLM

Stop the server with Ctrl+C. Install the model **once**, using just one of
these commands. The first explicitly downloads an archive; the second uses
an existing local copy. Both verify its SHA-256 and refuse to overwrite a
destination. The server never downloads the model.

```powershell
uv run --frozen rf-rag prepare-model --download
uv run --offline --frozen --no-sync rf-rag prepare-model --archive "C:\models\onnx.tar.gz"
```

The default model directory is `~/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx`.
If you already have the model, skip installation and set `RF_RAG_EMBEDDINGS_MODEL`
to the directory containing `model.onnx` and `tokenizer.json` in the server terminal.

Enable semantic search and start the server in that terminal:

```powershell
$env:RF_RAG_SEARCH_ENABLED='true'; uv run --offline --frozen --no-sync rf-rag serve --no-reload
```

From another terminal, index the sample and search its documentation:

```powershell
Invoke-RestMethod -NoProxy -Method Post -Uri 'http://127.0.0.1:8000/index/local' -ContentType 'application/json' -Body (@{root='tests/functionnal/data/index_local/workspace'} | ConvertTo-Json)
uv run --offline --frozen --no-sync rf-rag search "Keyword from resource" --doc-type keyword --limit 1
```

The sample contains three keywords and one test case. Use `--doc-type testcase`
to search tests. Without `--mode text`, the CLI requests semantic search.
The Chroma index is **in memory**: index again after each server restart or
after changing project files. A reindex replaces stale documents for that
workspace. Semantic queries search all workspaces indexed by that process.

The default provider is ONNX, not the Python `sentence-transformers` package.
The optional `sentence` provider needs that package and a compatible local
model. It is not part of the locked installation.

## API and server configuration

[Interactive API](http://127.0.0.1:8000/docs) · [Search contract](rf_rag/docs/design/US-162_search_contract.md)

| Method and path | Purpose |
| --- | --- |
| `GET /ping` | Server name, status and version |
| `GET /keywords`, `/tests`, `/libraries` | Inspect a workspace using the `root` parameter |
| `GET /context/keyword?name=KW%20One&root=tests/unit/data/metadata/small` | Direct calls found by static analysis, e.g. `Log` |
| `POST /index/local` | Read a JSON body such as `{"root":"."}`. Only an enabled semantic server stores vectors. |
| `GET /search?q=KW2` | Search the in-memory index; exact keyword names take priority |
| `GET /search?q=KW2&mode=text&root=.` | Search the files directly, without embeddings |
| `GET /stats` | Fixed counts for the library catalogue, not live index statistics |

The 11 library entries are a registry with sample documentation, **not**
a pre-indexed collection of complete libraries. The search corpus comes
from your workspaces. RF-RAG does not execute libraries to discover keywords.

Set environment variables before starting the server:

| Variable | Default | Effect |
| --- | --- | --- |
| `RF_RAG_SEARCH_ENABLED` | `false` | Enable vector indexing and semantic search |
| `RF_RAG_SEARCH_TOP_K` | `5` | Default result limit, 1–50. Override with `limit` or `--limit`. |
| `RF_RAG_SEARCH_MAX_DISTANCE` | Unset | Optional inclusive distance ceiling in semantic mode, even for exact names |
| `RF_RAG_EMBEDDINGS_MODEL` | Local cache | Model directory for installation and inference |

A lower `score` means a shorter vector distance. Exact keyword matches can
appear first even when their distance is higher. Text hits report `match`
instead. See [configuration](rf_rag/docs/design/US-158_config_search.md)
for details. The interactive `rf-rag menu` is separate from the `search` command.

## Tests

```powershell
$env:RF_RAG_SEARCH_ENABLED='false'; uv run --offline --frozen --no-sync pytest -q -rs --pythonwarnings=error --tb=short
```

Set `RF_RAG_TEST_MODEL` to an installed MiniLM directory to include the two
real-model tests. Without it, those tests are skipped. The functional ping
test runs its own loopback server on a free port.

[Changelog](CHANGELOG.md) · [Apache License 2.0](LICENSE)
