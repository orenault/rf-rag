# US-113 to US-116 — Direct keyword dependencies

`build_workspace_metadata(root)` collects keyword definitions from the workspace.
The suite and resource parsers pass each definition's direct calls to
`KeywordMeta.calls`. The `WorkspaceMetadata.dependency_graph` property builds
the graph on demand from that metadata. No RF execution, model or vector store
is needed.

For example, given the following definitions:

```robotframework
*** Keywords ***
Login
    [Documentation]    Start a user session.
    Open Session
    ${token}=    Get Token
Open Session
    BuiltIn.Log    Started
```

`get_dependencies("login")` returns `["Get Token", "Open Session"]`.
`get_dependencies("open_session")` returns `["BuiltIn.Log"]`.

- Callers are matched by case-folded names without whitespace or underscores.
  Definitions with the same normalized name in a workspace contribute to the
  same node. Library scope and imports are not resolved.
- Each edge records a direct call, including calls with result assignments
  and named keyword setups and teardowns. The returned list is sorted and
  removes identical spellings; the original target names are preserved.
- Unresolved targets are still useful and kept. No transitive traversal is
  performed, so recursive calls and cycles do not cause infinite loops.
- The parsers support English sections with spaces or tabs. Comments,
  documentation, argument continuations and control markers are not calls.
  Statements inside ordinary blocks are read statically, regardless of which
  branch runs. Inline IF bodies, variable targets, targets passed as arguments
  to keywords such as `Run Keyword`, and Python method bodies are not resolved.
