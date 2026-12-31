# RF-RAG 0.7.0

Find reusable Robot Framework keywords and test cases in your own project.
RF-RAG reads `.robot`, `.resource` and supported Python libraries without
running the tests. Use it directly in Python, in a terminal, in a browser or through a local API.
It does not generate tests or send project files to an LLM. Optional
workspace indexers and a Robot Framework library are available since 0.6.

## Explore a project in your browser

After installing the package, try the offline demo with **rf-rag web --demo**.
From a checkout, use:

```powershell
uv sync --frozen
uv run --offline --frozen --no-sync rf-rag web --demo
```

Open http://127.0.0.1:8767/ if the browser does not open automatically.
Search for **Valider la commande**, then compare OrderTools 1.0 and 2.0.
The sample shows three tests using the same keyword across two languages
and a fourth using a removed keyword. It needs no model or RF installation.

Use **🌐** to switch between English, French and German. Search by name,
translation, source or documentation. Filter by type or library, then page
through 30 definitions at a time. In the graph, type a name to get up to
eight suggestions. Use ↑/↓ and Enter or click a result.

**Stop** shuts down only this web server, after confirmation. The separate
**rf-rag serve** API remains available. Stop is disabled during an import.
Closing a browser tab does not stop the server. Use Ctrl+C in the terminal
if the browser is unavailable.

For your own project, run **rf-rag web PATH** or **rf-rag doctor --root PATH**.
**Statistics** separates project definitions from catalog versions. Select
a keyword to open its **Graph**. Click a node to change focus or an arrow to
inspect the exact call sites. Export a Mermaid file with the same view.
Mermaid is packaged locally and needs no CDN, Node.js or external service.

**Import** accepts local files, directories, ZIP archives, direct HTTPS URLs
and public GitHub or GitLab repositories. For a library version, choose the
Libdoc JSON export and optional translations, or run **rf-rag catalog import
libdoc.json**. Preview before confirming. Imported workspaces are isolated
and temporary. Outside demo mode, saving a library to the local catalog is
an explicit option. The **--catalog** flag includes saved libraries in text
search on the separate API server.
See the [0.7 guide](rf_rag/docs/design/v0.7.md) for a walkthrough,
translation bundles, version pins, CLI commands and API limitations.

## Explore without an HTTP server

Use **rf-rag browse PATH** or **rf-rag browse --demo** in a terminal.
Type to filter; use ↑/↓, Page Up/Down, Enter or the mouse. F2 changes the
definition type, F3 the library, and Esc returns to the results or quits.
For scripts, use **rf-rag browse --demo --query "Check Stock" --json**.
The existing **rf-rag search** command still queries the API.

In Python, use the same local analysis without a model, Robot Framework,
an HTTP server or Chroma:

```python
from rf_rag import open_workspace

project = open_workspace(demo=True)  # Or open_workspace("path/to/project")
page = project.search("Valider la commande", library="OrderTools", limit=10)
for item in page["items"]:
    context = project.context(item["id"])
    print(item["name"], item["version"], [t["test"]["name"] for t in context["tests"]])
print(project.statistics()["tests"])
```

Open the workspace again after changing files. Each snapshot is independent of
the web session and the API's vector index. This search is textual, not semantic.
Use **plugins=True** only for explicitly configured, trusted workspace plugins.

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

## Interactive menu and project configuration

Start the local server as above. In a second terminal, use:

```powershell
$env:RF_RAG_LANGUAGE='fr'; uv run --offline --frozen --no-sync rf-rag menu
```

In an interactive terminal, click an action or use **↑/↓** and **Enter**.
The menu stays visible above the results. **Tab** moves between fields and
buttons. **Esc** returns to the list or quits from the list. You can also use
**1** for a local folder, **2** for a public HTTPS source, **3** to search,
**4** for statistics, **5** for configuration or **6** to quit.

For a local folder, enter a server path or use **Browse** if Tk is available
and the server shares the local filesystem. The menu remembers the last
successfully indexed folder. In **Search**, press Enter for text search or
click **Semantic** to use the server's vector index. The top bar shows the
server address, version and document count. Configuration is available offline.

With redirected input or output, the menu keeps the line-based interface.
It accepts the same numbers, command names, `help`, `ping` and `exit`.

For repeatable settings, copy [rf-rag.example.toml](rf-rag.example.toml)
to `rf-rag.toml` in the working directory, or set `RF_RAG_CONFIG` to the file.
The server and CLI each read their own configuration. Restart them after edits.
CLI options override `RF_RAG_*` environment variables, which override TOML,
which overrides defaults. Relative TOML paths start at the config file.
Use forward slashes or TOML literal strings for Windows paths.

```toml
[api]
port = 8001
[cli]
language = "fr"
[search]
enabled = false
```

`rf-rag config` shows effective local settings. The menu and result labels use
English, French or German, with English fallback. Commands, option names and
API fields stay stable. The optional `[llm]` block describes a future consumer;
RF-RAG does not call it. Do not put credentials in the TOML.
See the [v0.5 contract](rf_rag/docs/design/v0.5.md) for all settings.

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
Chroma is **in memory by default**. For persistence, set `[chroma]` with
`path = ".chroma"` in the TOML, or set `RF_RAG_CHROMA_PERSIST_DIR`.
Use a dedicated directory and one server per index. A persistent index survives
restarts. Use a new directory when changing the embedding model; RF-RAG checks
the provider and model path, not changes to the files at that path. Reindex
after changing source files. Semantic search covers all workspaces in the index.

The default provider is ONNX, not the Python `sentence-transformers` package.
The optional `sentence` provider needs that package and a compatible local
model. It is not part of the locked installation.

## Indexing from the CLI

```powershell
uv run --offline --frozen --no-sync rf-rag index local "tests/functionnal/data/index_local/workspace"
uv run --offline --frozen --no-sync rf-rag stats
```

`rf-rag index url "https://example.org/tests.zip"` explicitly asks the **server**
to download a public RF file or workspace ZIP. Replace the example URL with
your own. No repository checkout, authentication or code execution is involved.
The printed server directory can be used as `--root` for text search and as
`root` for context requests, even without an embedding model. Reimport to
refresh. The server keeps an RF-only snapshot in the configured URL cache.
Use a trusted source; the files and their documentation are untrusted input.
See [limits and validation](rf_rag/docs/design/v0.5.md#url-import).

## API and server configuration

[Interactive API](http://127.0.0.1:8000/docs) · [Search contract](rf_rag/docs/design/US-162_search_contract.md)

| Method and path | Purpose |
| --- | --- |
| `GET /ping` | Server name, status and version |
| `GET /keywords`, `/tests`, `/libraries` | Inspect a workspace using the `root` parameter |
| `GET /context/keyword?name=KW%20One&root=tests/unit/data/metadata/small` | Direct calls found by static analysis, e.g. `Log` |
| `POST /index/local` | Read a JSON body such as `{"root":"."}`. Only an enabled semantic server stores vectors. |
| `POST /index/url` | Import a public HTTPS file or ZIP with `{"url":"https://example.org/tests.zip"}` |
| `GET /search?q=KW2` | Search the vector index; exact keyword names take priority |
| `GET /search?q=KW2&mode=text&root=.` | Search the files directly, without embeddings |
| `GET /stats` | Library catalogue only; use `?index=true` to include live vector count |
| `GET /analysis/stats?root=PATH` | Project definitions, call resolution and usage by library version |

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
for details. The menu uses the same search command and server as the CLI.

## Workspace plugins

No plugin is loaded by default. To enable an installed, trusted indexer,
set its entry-point name in the server configuration and restart the server:

```toml
[plugins]
enabled = ["notes"]  # Example only; install a matching plugin first.
```

`RF_RAG_ENABLED_PLUGINS` overrides this list with a JSON array, e.g.
`[]` disables all plugins. Only the server configuration controls loading.
Plugin keywords are available through `GET /keywords?kind=plugin`, text
search and direct context. Re-index affected workspaces after changing the
list to refresh stored vectors. See the [extension contract and example](rf_rag/docs/design/v0.6.md#plugin-architecture-us-143147).

## Tests

```powershell
$env:RF_RAG_SEARCH_ENABLED='false'; uv run --offline --frozen --no-sync pytest -q -rs --pythonwarnings=error --tb=short
```

Set `RF_RAG_TEST_MODEL` to an installed MiniLM directory to include the two
real-model tests. Without it, those tests are skipped. The functional ping
test runs its own loopback server on a free port.

### Robot Framework acceptance tests

Install the optional test group once, then run the suites offline:

```powershell
uv sync --frozen --group acceptance
uv run --offline --frozen --no-sync python tests/acceptance/run.py
```

No server is needed. The runner isolates user configuration and uses an
in-memory index. It runs ten cases without a model, or eleven when
`RF_RAG_TEST_MODEL` points to a local MiniLM installation. Open
`build/acceptance/report.html` for the results. The regular `uv sync --frozen`
does not install Robot Framework. For your own suites, import
`rf_rag.robot_library.RFRagLibrary`. See the [keyword reference](rf_rag/docs/design/v0.6.md#robot-framework-library-us-148149).

[Changelog](CHANGELOG.md) · [Apache License 2.0](LICENSE)
