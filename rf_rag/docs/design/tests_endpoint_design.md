# /tests Endpoint – Design Specification (v0.2)

## Purpose

The `/tests` endpoint exposes the list of Robot Framework test cases detected
in a workspace.

It is intended to provide a structured, machine-readable view of test cases
for indexing, RAG, and analysis purposes.

---

## Endpoint



GET /tests?root=<path>


### Query parameters

| Name | Type | Required | Description |
|-----|------|----------|-------------|
| root | string | no | Root directory of the workspace to scan. Defaults to current directory. |

---

## Data Source

The endpoint relies on:

- `build_workspace_metadata(root)`
- `WorkspaceMetadata.test_cases`

Test cases are collected from:
- `.robot` suite files
- `*** Test Cases ***` or `*** Tasks ***` sections

---

## Response Structure

The endpoint returns a **list of test case objects**.

### Test case object

| Field | Type | Description |
|------|------|-------------|
| name | string | Test case name |
| suite | string | Suite name (derived from `.robot` filename) |
| path | string | Absolute path to the `.robot` file |
| lineno | integer | Line number where the test case is defined |
| documentation | string \| null | Documentation extracted from `[Documentation]` |

---

## Example Response

```json
[
  {
    "name": "My Test Case",
    "suite": "ExampleSuite",
    "path": "/workspace/tests/example.robot",
    "lineno": 12,
    "documentation": "This test validates login."
  }
]

Ordering

Results are sorted alphabetically by:

suite name

test case name

This ensures stable output for testing and indexing.

Error Handling

If the workspace path does not exist, an HTTP 404 error is returned.

If no test cases are found, an empty list is returned.

Notes

The endpoint does not resolve resource imports.

No execution or runtime analysis is performed.

This endpoint is read-only and side-effect free.

