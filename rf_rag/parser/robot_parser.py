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

    current_testcase: Optional[RobotTestCase] = None
    current_keyword: Optional[RobotKeyword] = None

    for idx, raw_line in enumerate(lines, start=1):
        # Changement de section éventuel
        maybe_section = _detect_section(raw_line)
        if maybe_section is not None:
            current_section = maybe_section
            section_indent = _leading_spaces(raw_line)
            # On reset le contexte de test/keyword courant
            current_testcase = None
            current_keyword = None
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

        # ---------------------------------------------------------------------
        # SETTINGS
        # ---------------------------------------------------------------------
        if current_section == "settings":
            key = first
            value = " ".join(cells[1:]) if len(cells) > 1 else ""
            suite.settings.setdefault(key, []).append(value)

            if key.lower() == "resource" and value:
                # On garde la valeur brute, la résolution sera faite plus tard
                suite.resources.append(value)

        # ---------------------------------------------------------------------
        # TEST CASES / TASKS
        # ---------------------------------------------------------------------
        elif current_section == "testcases":
            # Premier test : on fixe l'indent de référence
            if testcase_indent is None:
                testcase_indent = indent

            if indent == testcase_indent:
                # Nouveau test-case
                current_testcase = RobotTestCase(name=first, lineno=idx)
                suite.test_cases.append(current_testcase)
            elif indent > testcase_indent and current_testcase is not None:
                # Corps du test → on ne prend en doc que [Documentation] + "..."
                if first == "[Documentation]":
                    doc_text = " ".join(cells[1:]) if len(cells) > 1 else ""
                    if current_testcase.documentation:
                        current_testcase.documentation += "\n" + doc_text
                    else:
                        current_testcase.documentation = doc_text
                elif first == "..." and current_testcase.documentation:
                    cont = " ".join(cells[1:]) if len(cells) > 1 else ""
                    current_testcase.documentation += "\n" + cont
                # Autres lignes (Log, etc.) → ignorées pour la doc

        # ---------------------------------------------------------------------
        # KEYWORDS
        # ---------------------------------------------------------------------
        elif current_section == "keywords":
            # Premier keyword : on fixe l'indent de référence
            if keyword_indent is None:
                keyword_indent = indent

            if indent == keyword_indent:
                # Nouvelle définition de keyword
                current_keyword = RobotKeyword(name=first, lineno=idx)
                suite.keywords.append(current_keyword)
            elif indent > keyword_indent and current_keyword is not None:
                # Corps du keyword → doc uniquement sur [Documentation] + "..."
                if first == "[Documentation]":
                    doc_text = " ".join(cells[1:]) if len(cells) > 1 else ""
                    if current_keyword.documentation:
                        current_keyword.documentation += "\n" + doc_text
                    else:
                        current_keyword.documentation = doc_text
                elif first == "..." and current_keyword.documentation:
                    cont = " ".join(cells[1:]) if len(cells) > 1 else ""
                    current_keyword.documentation += "\n" + cont
                # Autres lignes (Log, etc.) → ignorées pour la doc

        else:
            # Section inconnue ou non gérée
            continue

    return suite
