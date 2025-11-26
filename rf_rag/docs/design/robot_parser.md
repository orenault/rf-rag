# RF-RAG — .robot Parser Design (US 32–36)

## Version
**Target Version:** v0.2.0  
**User Stories covered:**  
- #32 Design .robot parser  
- #33 Implement .robot keywords parsing  
- #34 Implement .robot test case parsing  
- #35 Handle .robot suite settings  
- #36 Unit tests: .robot parser basic  

Status: **Design + Implementation + Tests READY**

---

## 1. Goal

Provide a **lightweight, English-only .robot file parser** for RF-RAG v0.2.0.

This parser must:

- Work on plain `.robot` files (suites)
- Detect and extract:
  - Suite name
  - Test cases (names, line numbers)
  - Keywords (names, line numbers)
  - Settings (especially `Resource`)
  - List of resource imports
- Be **pure Python**, no Robot Framework dependency
- Be robust but intentionally limited for the MVP

It does **not** interpret the full Robot grammar. It is a structural parser, not an executor.

---

## 2. Scope & limitations (v0.2.0)

### In scope

- Only **English section headers**:
  - `*** Settings ***`
  - `*** Test Cases ***`
  - `*** Tasks ***` (treated as test cases)
  - `*** Keywords ***`
- Space-separated table syntax (no `|` pipe tables)
- Basic extraction:
  - Test case names
  - Keyword names
  - Settings key + value(s)
  - Resource imports (`Resource    path/to/file.resource`)
- Line numbers for tests and keywords

### Explicitly out of scope (for v0.2.0)

Ces points sont prévus pour plus tard (v0.3+) :

- Sections localisées (autres langues que l’anglais)
- Pipe table syntax (`| *** Settings *** |`, etc.)
- FOR loops, IF/ELSE, etc.
- Tags, documentation, timeouts, etc. comme champs structurés
- Parsing récursif des `Resource`
  - En v0.2.0, on fait **uniquement la liste** des resources par fichier.
  - Un module de plus haut niveau gérera ensuite la recursion + détection de cycles.

---

## 3. Data model

On introduit des dataclasses simples :

```python
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Optional

@dataclass
class RobotKeyword:
    name: str
    lineno: int
    documentation: Optional[str] = None

@dataclass
class RobotTestCase:
    name: str
    lineno: int
    documentation: Optional[str] = None

@dataclass
class RobotSuite:
    path: Path
    name: str
    test_cases: List[RobotTestCase] = field(default_factory=list)
    keywords: List[RobotKeyword] = field(default_factory=list)
    settings: Dict[str, List[str]] = field(default_factory=dict)
    resources: List[str] = field(default_factory=list)
