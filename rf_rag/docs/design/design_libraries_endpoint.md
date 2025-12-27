# Endpoint: /libraries

## Purpose

Expose discovered Python libraries and their keywords from a Robot Framework workspace.

This endpoint allows consumers (UI, RAG pipeline, CLI) to list:
- Python libraries detected in the workspace
- Keywords defined in each library
- Source file location

## Endpoint

GET /libraries

## Query Parameters

| Name | Type | Required | Description |
|-----|------|----------|-------------|
| root | string | yes | Path to the workspace root directory |

## Response Format (JSON)

The endpoint returns a list of libraries.

```json
[
  {
    "library": "ExampleLibrary",
    "path": "/abs/path/example_library.py",
    "keywords": [
      {
        "name": "Keyword One",
        "lineno": 10,
        "documentation": "Documentation text"
      }
    ]
  }
]

Semantics

One entry per Python library

library is the class name

path is the absolute file path

keywords contains public Robot keywords only

Private methods and magic methods are excluded

Errors

400 if root is missing

404 if workspace does not exist