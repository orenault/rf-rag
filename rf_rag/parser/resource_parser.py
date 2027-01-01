from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Optional
import re
from itertools import takewhile

from .keyword_body import Call, Import, read_keyword_row, record_import
from .locales import language_codes, syntax


# -----------------------------------------------------------------------------  
# Data models
# -----------------------------------------------------------------------------  

@dataclass
class ResourceKeyword:
    name: str
    lineno: int
    documentation: Optional[str] = None
    calls: list[str] = field(default_factory=list)
    steps: list[Call] = field(default_factory=list)
    arguments: list[str] = field(default_factory=list)
    continuation: str = field(default="", repr=False)


@dataclass
class ResourceFile:
    path: Path
    name: str
    keywords: List[ResourceKeyword] = field(default_factory=list)
    settings: Dict[str, List[str]] = field(default_factory=dict)
    resources: List[str] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    languages: tuple[str, ...] = ("en",)
    libraries: List[str] = field(default_factory=list)


# -----------------------------------------------------------------------------  
# Regex helpers
# -----------------------------------------------------------------------------  

SECTION_RE = re.compile(r"^\*{3}\s*(.+?)\s*\*{3}$")
ROW_SPLIT_RE = re.compile(r"\s{2,}|\t+")


def _detect_section(line: str) -> Optional[str]:
    """Return: settings | keywords | variables | None."""
    stripped = line.strip()
    if not stripped:
        return None

    m = SECTION_RE.match(stripped)
    if not m:
        return None

    name = m.group(1).strip().lower()

    if name == "settings":
        return "settings"
    if name == "keywords":
        return "keywords"
    if name == "variables":
        return "variables"

    return None


def _split_row(line: str) -> List[str]:
    """Split a row based on 2+ spaces or tab."""
    line = line.rstrip()
    if not line:
        return []
    return [c for c in ROW_SPLIT_RE.split(line) if c]


def _leading_spaces(line: str) -> int:
    """Return number of leading spaces (tabs comptés comme 4 espaces)."""
    expanded = line.replace("\t", "    ")
    count = 0
    for ch in expanded:
        if ch == " ":
            count += 1
        else:
            break
    return count


# -----------------------------------------------------------------------------  
# Parser
# -----------------------------------------------------------------------------  

def parse_resource_file(path: Path, *, languages=()) -> ResourceFile:
    """Parse a .resource file (limited v0.2 MVP)."""

    if not path.exists():
        raise FileNotFoundError(path)

    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    lines = text.splitlines()
    codes = language_codes(lines, languages)
    headers, translations = syntax(codes)

    rf = ResourceFile(path=path, name=path.stem, languages=codes)

    current_section: Optional[str] = None
    keyword_indent: Optional[int] = None
    current_keyword: Optional[ResourceKeyword] = None
    keyword_documentation = False

    for idx, raw_line in enumerate(lines, start=1):

        # --- detect section header --------------------------------------------------
        maybe = _detect_section(raw_line)
        if SECTION_RE.match(raw_line.strip()):
            section = SECTION_RE.match(raw_line.strip()).group(1).casefold()
            if section in headers:
                maybe = _detect_section("*** " + headers[section] + " ***")
            current_section = maybe
            keyword_indent = None
            current_keyword = None
            continue

        # ignore empty & comments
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

        # -------------------------------------------------------------------------
        # SETTINGS
        # -------------------------------------------------------------------------
        if current_section == "settings":
            record_import(rf, cells, idx)
            key = first
            value = " ".join(cells[1:]) if len(cells) > 1 else ""

            rf.settings.setdefault(key, []).append(value)

            # extract Resources & Libraries
            low = key.lower()
            if low == "resource" and value:
                rf.resources.append(value)
            elif low == "library" and value:
                rf.libraries.append(value)

            continue

        # -------------------------------------------------------------------------
        # VARIABLES (ignored entirely)
        # -------------------------------------------------------------------------
        if current_section == "variables":
            continue

        # -------------------------------------------------------------------------
        # KEYWORDS
        # -------------------------------------------------------------------------
        if current_section == "keywords":
            # Premier keyword : on fixe l'indent de référence
            if keyword_indent is None:
                keyword_indent = indent

            # Nouvelle définition de keyword (ligne alignée sur le header)
            if indent == keyword_indent and not first.startswith("#"):
                current_keyword = ResourceKeyword(name=first, lineno=idx)
                keyword_documentation = False
                rf.keywords.append(current_keyword)
                continue

            # Corps du keyword : lignes plus indentées
            if indent > keyword_indent and current_keyword is not None:
                keyword_documentation = read_keyword_row(
                    current_keyword, cells, keyword_documentation, idx
                )

            continue

        # -------------------------------------------------------------------------
        # everything else ignored
        # -------------------------------------------------------------------------

    return rf
