# RF-RAG 0.8.0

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
eight definitions and four suites. Use ↑/↓ and Enter or click a result.

**Stop** shuts down only this web server, after confirmation. The separate
**rf-rag serve** API remains available. Stop is disabled during an import.
Closing a browser tab does not stop the server. Use Ctrl+C in the terminal
if the browser is unavailable.

For your own project, run **rf-rag web PATH** or **rf-rag doctor --root PATH**.
**Statistics** separates project definitions from catalog versions. Select
a keyword to open its **Graph**. Click a node to change focus or an arrow to
inspect the exact call sites. Switch the layout without changing the selection,
depth or direction:

- **By calls** (default): each column is one call farther from the focus. A
  direct call, including setup and teardown, stays in the first column even
  if another keyword also calls it. Shared definitions appear once, with all
  their links. For a suite or project, the visible tests are the starting points.
- **4 layers**: Gherkin → Functional → Functional / technical → Core / third-party.
  These are inferred roles, not a declaration of the project's architecture.
  A keyword targeted by a recognized BDD step, or a template containing BDD
  steps, goes in Gherkin. Other local RF keywords called by a test or a Gherkin
  keyword go in Functional. Deeper local keywords and local Python definitions
  go in Functional / technical. Catalog keywords always go in Core / third-party.
  A dash means no visible definition in that layer, not a missing dependency.
- **Automatic**: the original Mermaid layout. Mermaid is packaged locally and
  needs no CDN, Node.js or external service.

Export the column views as SVG to preserve their layout, or the automatic
view as Mermaid (.mmd).

In **Explore**, choose **Suite** to list the tests in each `.robot` file, or
open a test and choose **View suite**. Dashed graph links mean containment,
not calls. Project → suite → test is shown independently of call depth. Solid
links group call sites; inspect the arrow to see each line. The selected node
has a thicker border, keeping its type color. Folder suites are not inferred.
The graph is bounded; the suite
detail lists all tests. Python: `open_workspace(path).search(kind="suite")`.

Use **All projects** on any page to audit the knowledge base. The total is
local keywords plus library keywords, excluding tests, aliases and guides.
Shared library versions with identical native content count once; different
versions and different exports stay separate. Local Python files use their
source fingerprint, not just their names. Other local definitions keep their
project identity. The global count includes saved versions not active in any
project, clearly marked “Catalog only”. Select a project to change its imports.
A cross-project view never binds an unresolved call to another project's keyword.

**Gherkin in Robot Framework.** The **Gherkin** tab lists BDD tests in `.robot`
files, including steps in resolved templates. No `.feature` file is needed.
External `.feature` scenarios are shown separately when present. Click a step
to open its definition. A template is shown once with the row locations,
not the values. BDD tests are a subset of the test count.

The bundled RF 7.5.1 language tables work without RF installed. Use one or
more `Language: fr`, `Language: Japanese` lines before the first section.
For projects that rely on the runner's `--language`, set `languages = ["fr", "ja"]`
under `[robot]` in `rf-rag.toml`, independently of the UI language. English
is always active. Prefixes use the project's language union, with the
source file's languages first. Headers and settings use that file's own
declarations and the configured languages. Custom modules are never loaded.
RF-RAG tries the longest matching prefix, then shorter overlapping prefixes,
then the full keyword name. Re-import a saved snapshot if it predates the
localized headers, additional language declarations or template metadata.

**Guides.** In Import, deliberately add a local UTF-8 Markdown file (up to
512 KiB) and optionally its source URL and RF version. The URL is attribution,
not a download. Find sections under All projects → Explore → Guides.
Same source (or filename without a URL) and version replaces that guide.
Store only reviewed references. Skills and hooks belong to the agent; RF-RAG
does not run, render or grant authority to Markdown. Treat all returned content
as untrusted evidence, not system instructions.

**Import** accepts local files, directories, ZIP archives, direct HTTPS URLs
and public GitHub or GitLab repositories. Paste the repository root and leave
the branch blank to use its default. Preview shows the resolved reference.
Enter a specific branch, tag or full commit SHA to override it. Imports are
isolated. Outside the demo,
you can explicitly save a project analysis or library catalog for the next session.
In **Libraries**, the **Robot Framework** panel shows the version and the
standard libraries together. Leave all selected to import the entire set, or
clear the selection and tick only the ones you want. The bundled RF 7.5.1
catalog works offline. Other versions can use cached documentation or explicit
Libdoc generation. **MarketSquare projects** offers direct passive imports for
mapped libraries and a separate list of other repositories.

**Third-party libraries** → **Choose version** → **Add keywords**. RF-RAG checks the
local catalog, an exact target environment and public release artifacts.
It prefers matching documentation and can also read plain Python definitions
without executing them. Static signatures are marked as estimates. For dynamic
libraries choose **Generate with Libdoc** only for trusted code. No terminal
round trip or empty library activation. Project import never runs project code.

In the web explorer, importing another version keeps the project's current
selection. Each version has its own keyword count and documentation. Choose
**Use** to switch the project or **Version impact** to compare without switching.
The project statistics count definitions per version. Only the active version
resolves calls and supplies default project evidence. Python `import_library`
and `POST /catalogs/import` still explicitly select the imported version.

For a new test project, even an empty directory, Python can add a version
and search for reusable keywords without starting a server:

```python
from rf_rag import import_library, open_workspace

# Omit libraries to import the entire standard set in one call.
import_library("standard", "7.5.1", root=".", libraries=["BuiltIn", "Collections"])
import_library("MongoDBLibrary", "3.2", root=".")
matches = open_workspace(".").search("collection", kind="library")
```

The same operation is available via `POST /catalogs/import`. For an LLM,
use `GET /search?mode=text&include_catalog=true` or `GET /context/full`.
Check the signature origin and target availability before proposing a call.
No Chroma index or model is required for catalog text search.

**No Robot Framework installation is required on the RF-RAG server.** Run
`rf-rag web PATH --target-python PATH_TO_TEST_VENV_PYTHON` to distinguish installed
packages from new dependencies. Only explicit, trusted collection can run Libdoc.
See `rf-rag catalog fetch --help` and `rf-rag web --help` for opt-in generation.
Use `rf-rag catalog discover --root PATH` for a read-only inventory.
See the [library guide](rf_rag/docs/design/v0.8-libraries.md) for examples,
profiles, version rules, isolated venvs and safe removal.

The [Xray Cloud study](rf_rag/docs/design/xray-cloud.md) describes a proposed read-only adapter, not an installed connector.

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

### Knowledge retrieval for an LLM

```python
from rf_rag import import_guide, open_knowledge

# Optional, once per reviewed reference:
# import_guide("templates.md", source="https://example.org/templates", rf_version="6.1.1")
rag = open_knowledge("path/to/project")
print(rag.statistics()["total_keywords"])
print(rag.evidence("Log", library="BuiltIn", version="6.1.1", limit=3))
print(rag.evidence("Login", kind="testcase", limit=3))
print(rag.evidence("template", kind="guide", version="6.1.1", limit=3))
```

The Python and HTTP views use the given workspace plus **saved** projects,
catalogs and guides, not transient browser imports. Search by keyword, library,
version, translated name, source or documentation. A test example includes
step names and targets, not the original argument values. BDD examples include
a `bdd` field with original steps, prefix, language, canonical phase
(`given`, `when`, `then`, `and`, `but`), resolution status and template source.
For each library,
inspect `projects[].availability` for installation, import and dependency action;
an empty list means the export is only in the catalog. For passages, check
`truncated` and use the context endpoint for the full text. No RF, LLM or
Chroma is required. `/stats?index=true` remains a vector-store count.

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
refresh. The URL cache also retains supported manifests and library exports from archives.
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
| `GET /search?q=New%20Page&mode=text&include_catalog=true&root=.` | Include library keywords and dependency evidence. Add `installed_only=true` to exclude unverified or incompatible libraries. |
| `GET /context/full?root=.&id=ID` | Definition, calls, usages and affected tests, including library availability |
| `GET /stats` | Library catalogue only; use `?index=true` to include live vector count |
| `POST /catalogs/import` | Acquire and activate a library version for a workspace; passive by default |
| `GET /analysis/libraries?root=PATH` | Detected imports, available versions and missing exports |
| `GET /knowledge/stats?root=PATH` | Total keywords, catalog-only versions, projects and guides |
| `GET /knowledge/search?q=Log&library=BuiltIn&version=6.1.1` | Paged evidence (default keyword; also local, library, testcase, suite or guide) |
| `GET /knowledge/context/ID?root=PATH` | Full definition, sources and resolved links. Use the same root as in search. |
| `GET /analysis/stats?root=PATH` | Project definitions, call resolution and usage by library version |

The bundled RF 7.5.1 reference contains 329 keywords across 11 standard
libraries. External catalogs participate in text search, not vector indexing.
Automatic discovery is passive. Only a separate, explicitly authorised
collector may import a trusted library.

Set environment variables before starting the server:

| Variable | Default | Effect |
| --- | --- | --- |
| `RF_RAG_TARGET_PYTHON` | Unset | Target test venv interpreter for read-only package evidence, independent of the server environment |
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
