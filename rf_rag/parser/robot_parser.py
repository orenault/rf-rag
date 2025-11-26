from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
import re


# -----------------------------
# Data models
# -----------------------------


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


# -----------------------------
# Internal helpers
# -----------------------------

SECTION_RE = re.compile(r"^\*{3}\s*(.+?)\s*\*{3}$")
ROW_SPLIT_RE = re.compile(r"\s{2,}|\t+")


def _detect_section(line: str) -> Optional[str]:
    """Detect the Robot Framework section type from a header line.

    Returns one of: "settings", "testcases", "keywords", or None.
    """
    stripped = line.strip()
    if not stripped:
        return None

    m = SECTION_RE.match(stripped)
    if not m:
        return None

    name = m.group(1).strip().lower()
    if name == "settings":
        return "settings"
    if name in ("test cases", "tasks"):
        return "testcases"
    if name == "keywords":
        return "keywords"
    return None


def _split_row(line: str) -> List[str]:
    """Split a Robot Framework row into cells.

    - On suppose une syntaxe "space-separated" avec ≥ 2 espaces (ou tab) entre les cellules.
    - Les tables avec | ne sont pas prises en charge en v0.2.0.
    """
    line = line.rstrip()
    if not line:
        return []
    return [cell for cell in ROW_SPLIT_RE.split(line) if cell]


def _leading_spaces(line: str) -> int:
    """Return the number of leading spaces in a line.

    Tabs sont traités comme 4 espaces pour simplifier.
    """
    expanded = line.replace("\t", "    ")
    count = 0
    for ch in expanded:
        if ch == " ":
            count += 1
        else:
            break
    return count


# -----------------------------
# Public API
# -----------------------------


def parse_robot_file(path: Path) -> RobotSuite:
    """Parse a .robot suite file and return a RobotSuite structure.

    Limitations (v0.2.0):
    - Sections anglaises uniquement (Settings, Test Cases, Tasks, Keywords)
    - Pas de localisation
    - Pas de tables avec pipes
    - Pas de récursion sur les Resource (on ne fait que les lister)
    """
    if not path.exists():
        raise FileNotFoundError(path)

    text = path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()

    suite = RobotSuite(path=path, name=path.stem)

    current_section: Optional[str] = None
    section_indent: Optional[int] = None
    testcase_indent: Optional[int] = None
    keyword_indent: Optional[int] = None

    for idx, raw_line in enumerate(lines, start=1):
        # Changement de section éventuel
        maybe_section = _detect_section(raw_line)
        if maybe_section is not None:
            current_section = maybe_section
            section_indent = _leading_spaces(raw_line)
            if current_section == "testcases":
                testcase_indent = None
            elif current_section == "keywords":
                keyword_indent = None
            continue

        # Lignes vides ou commentaires → ignorées
        if not raw_line.strip():
            continue
        if raw_line.lstrip().startswith("#"):
            continue

        cells = _split_row(raw_line)
        if not cells:
            continue

        first = cells[0]
        indent = _leading_spaces(raw_line)

        if current_section == "settings":
            key = first
            value = " ".join(cells[1:]) if len(cells) > 1 else ""
            suite.settings.setdefault(key, []).append(value)

            if key.lower() == "resource" and value:
                # On garde la valeur brute, la résolution sera faite plus tard
                suite.resources.append(value)

        elif current_section == "testcases":
            # Première ligne non vide/non comentée après le header → définit l'indent des noms de tests
            if testcase_indent is None:
                testcase_indent = indent
                suite.test_cases.append(RobotTestCase(name=first, lineno=idx))
            else:
                # Nouveau test si la ligne est alignée sur le premier nom de test
                if indent == testcase_indent:
                    suite.test_cases.append(RobotTestCase(name=first, lineno=idx))
                # Sinon, on considère que c'est le body du test → ignoré ici

        elif current_section == "keywords":
            if keyword_indent is None:
                keyword_indent = indent
                suite.keywords.append(RobotKeyword(name=first, lineno=idx))
            else:
                if indent == keyword_indent:
                    suite.keywords.append(RobotKeyword(name=first, lineno=idx))
                # Lignes plus indentées → body du keyword, ignoré ici

        else:
            # Section inconnue ou non gérée
            continue

    return suite
