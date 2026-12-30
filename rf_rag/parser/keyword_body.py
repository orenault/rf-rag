import re
from typing import Protocol


class KeywordBody(Protocol):
    documentation: str | None
    calls: list[str]


_ASSIGNMENT = re.compile(r"[$@&]\{[^{}]+\}\s*=?")
_CONTROLS = {
    "IF", "ELSE IF", "ELSE", "END", "FOR", "WHILE", "TRY", "EXCEPT",
    "FINALLY", "RETURN", "BREAK", "CONTINUE", "VAR", "GROUP",
}


def _call_name(cells: list[str]) -> str | None:
    """Read the statically named target of a single keyword statement."""
    index = 0
    while index < len(cells) and _ASSIGNMENT.fullmatch(cells[index]):
        index += 1
    if index == len(cells):
        return None

    name = cells[index].strip()
    if name.upper() in {"[SETUP]", "[TEARDOWN]"}:
        if index + 1 == len(cells):
            return None
        name = cells[index + 1].strip()
        if name.casefold() == "none":
            return None
    if not name or name.startswith(("[", "#", "$", "@", "&", "%")):
        return None
    if name == "..." or name.upper() in _CONTROLS:
        return None
    return name


def read_keyword_row(keyword: KeywordBody, cells: list[str], in_documentation: bool) -> bool:
    """Process a keyword body row and track consecutive documentation lines."""
    first = cells[0]
    if first.casefold() == "[documentation]" or (first == "..." and in_documentation):
        text = " ".join(cells[1:])
        keyword.documentation = (
            f"{keyword.documentation}\n{text}" if keyword.documentation else text
        )
        return True

    name = _call_name(cells)
    if name:
        keyword.calls.append(name)
    return False
