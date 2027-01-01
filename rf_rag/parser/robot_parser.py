from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
import re
from itertools import takewhile

from .keyword_body import Call, Import, read_keyword_row, record_import
from .locales import language_codes, syntax


# -----------------------------
# Data models
# -----------------------------


@dataclass
class RobotKeyword:
    name: str
    lineno: int
    documentation: Optional[str] = None
    calls: list[str] = field(default_factory=list)
    steps: list[Call] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)
    continuation: str = field(default="", repr=False)


@dataclass
class RobotTestCase:
    name: str
    lineno: int
    documentation: Optional[str] = None
    calls: list[str] = field(default_factory=list)
    steps: list[Call] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)
    continuation: str = field(default="", repr=False)


@dataclass
class RobotSuite:
    path: Path
    name: str
    test_cases: List[RobotTestCase] = field(default_factory=list)
    keywords: List[RobotKeyword] = field(default_factory=list)
    settings: Dict[str, List[str]] = field(default_factory=dict)
    resources: List[str] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    languages: tuple[str, ...] = ("en",)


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


def _read_test(test, rows, defaults):
    # Settings may follow data rows. Resolve the effective template before parsing the body.
    settings = defaults.copy()
    body = []
    for line, cells in rows:
        key = cells[0].casefold()
        if key in {"[template]", "[setup]", "[teardown]"}:
            settings[key[1:-1]] = line, cells[1:]
        else:
            body.append((line, cells))

    def fixture(role):
        if role in settings:
            line, args = settings[role]
            read_keyword_row(test, [f"[{role}]", *args], False, line)

    fixture("setup")
    test.continuation = ""
    _, args = settings.get("template", (0, []))
    template = args[0] if args and args[0].casefold() != "none" else ""
    documentation = False
    for line, cells in body:
        first = cells[0]
        if template and not first.startswith("[") and first != "..." and first not in {
                "FOR", "IF", "ELSE IF", "ELSE", "END", "TRY", "EXCEPT", "FINALLY", "WHILE",
                "BREAK", "CONTINUE", "RETURN", "VAR", "GROUP"}:
            test.steps.append(Call(template, line, tuple(cells), "template"))
            if not template.startswith(("$", "@", "&", "%")):
                test.calls.append(template)
            test.continuation = "call"
            documentation = False
        else:
            documentation = read_keyword_row(test, cells, documentation, line)
    fixture("teardown")


def parse_robot_file(path: Path, *, languages=()) -> RobotSuite:
    """Parse a .robot suite file and return a RobotSuite structure.

    Space-separated rows; resource resolution is handled by the analysis layer.
    """
    if not path.exists():
        raise FileNotFoundError(path)

    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    lines = text.splitlines()
    codes = language_codes(lines, languages)
    headers, translations = syntax(codes)

    suite = RobotSuite(path=path, name=path.stem, languages=codes)

    current_section: Optional[str] = None
    section_indent: Optional[int] = None
    testcase_indent: Optional[int] = None
    keyword_indent: Optional[int] = None

    current_testcase: Optional[RobotTestCase] = None
    current_keyword: Optional[RobotKeyword] = None
    keyword_documentation = False
    defaults = {}
    test_rows = []

    for idx, raw_line in enumerate(lines, start=1):
        # Changement de section éventuel
        maybe_section = _detect_section(raw_line)
        if SECTION_RE.match(raw_line.strip()):
            section = SECTION_RE.match(raw_line.strip()).group(1).casefold()
            if section in headers:
                maybe_section = _detect_section("*** " + headers[section] + " ***")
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

        cells = list(takewhile(lambda cell: not cell.startswith("#"), cells))
        if not cells:
            continue
        if current_section == "settings" or cells[0].startswith("["):
            cells[0] = translations.get(cells[0].casefold(), cells[0])
        first = cells[0]
        indent = _leading_spaces(raw_line)

        # ---------------------------------------------------------------------
        # SETTINGS
        # ---------------------------------------------------------------------
        if current_section == "settings":
            record_import(suite, cells, idx)
            group, _, role = first.casefold().partition(" ")
            if group in {"test", "task"} and role in {"template", "setup", "teardown"}:
                defaults[role] = idx, cells[1:]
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
                test_rows.append([])
            elif indent > testcase_indent and current_testcase is not None:
                test_rows[-1].append((idx, cells))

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
                keyword_documentation = False
                suite.keywords.append(current_keyword)
            elif indent > keyword_indent and current_keyword is not None:
                keyword_documentation = read_keyword_row(
                    current_keyword, cells, keyword_documentation, idx
                )

        else:
            # Section inconnue ou non gérée
            continue

    for test, rows in zip(suite.test_cases, test_rows):
        _read_test(test, rows, defaults)
    return suite
