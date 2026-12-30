# US-117 to US-119 — GET /context/keyword

Return the direct keyword calls found in a workspace. The endpoint builds
metadata from disk for each request. It does not depend on `/index/local`,
Chroma, a model or the search flag.

- `name` (required): keyword name. Matching ignores case, whitespace and
  underscores. The response echoes the requested spelling.
- `root` (optional): directory on the server, relative to its working directory
  or absolute. Defaults to the server's current working directory. Use an
  explicit directory to isolate one project.

Example, with the server started from the repository root:

```http
GET /context/keyword?name=KW%20One&root=tests%2Funit%2Fdata%2Fmetadata%2Fsmall
```

```json
{"keyword":"KW One","calls":["Log"]}
```

The existing response shape is preserved. An unknown keyword or a definition
without calls returns HTTP 200 with an empty `calls` list. A missing or blank
name returns 422. A nonexistent root or a file instead of a directory returns
400. See [the graph design](dependency_graph.md) for parsing limitations and
how same-name definitions are combined.

Use only with trusted clients: the server reads the requested local workspace.
