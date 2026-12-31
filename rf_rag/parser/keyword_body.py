"""Preserve original call sites alongside the legacy list of direct calls."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Call:
    name: str
    line: int
    args: tuple[str, ...] = ()
    role: str = "call"


@dataclass(frozen=True)
class Import:
    kind: str
    name: str
    line: int
    args: tuple[str, ...]


_ASSIGNMENT = re.compile(r"[$@&]\{[^{}]+\}\s*=?")
_CONTROLS = {
    "IF", "ELSE IF", "ELSE", "END", "FOR", "WHILE", "TRY", "EXCEPT",
    "FINALLY", "RETURN", "BREAK", "CONTINUE", "VAR", "GROUP",
}


def read_keyword_row(keyword, cells: list[str], in_documentation: bool, line: int) -> bool:
    first = cells[0].casefold()
    if first == "[documentation]" or (first == "..." and in_documentation):
        keyword.continuation = ""
        text = " ".join(cells[1:])
        keyword.documentation = (
            f"{keyword.documentation}\n{text}" if keyword.documentation else text
        )
        return True
    if first == "[arguments]":
        keyword.arguments.extend(cells[1:])
        keyword.continuation = "arguments"
        return False
    if first == "...":
        if keyword.continuation == "arguments":
            keyword.arguments.extend(cells[1:])
        elif keyword.continuation == "call":
            last = keyword.steps[-1]
            keyword.steps[-1] = Call(last.name, last.line, last.args + tuple(cells[1:]), last.role)
        return False
    keyword.continuation = ""
    index = 0
    while index < len(cells) and _ASSIGNMENT.fullmatch(cells[index]):
        if index + 1 == len(cells) and not cells[index].endswith("="):
            break
        index += 1
    if index == len(cells):
        return False
    name = cells[index].strip()
    role = "call"
    if name.upper() in {"[SETUP]", "[TEARDOWN]"}:
        role = name[1:-1].lower()
        index += 1
        if index == len(cells) or cells[index].casefold() == "none":
            return False
        name = cells[index].strip()
    if not name or name.startswith(("[", "#")) or name.upper() in _CONTROLS:
        return False
    if not name.startswith(("$", "@", "&", "%")):
        keyword.calls.append(name)
    keyword.steps.append(Call(name, line, tuple(cells[index+1:]), role))
    keyword.continuation = "call"
    return False


def record_import(owner, cells, line):
    key = cells[0].casefold()
    if key in {"resource", "library"} and len(cells) >= 2:
        owner.imports.append(Import(key, cells[1], line, tuple(cells[2:])))
    elif key == "..." and owner.imports and owner.imports[-1].line == line - 1:
        last = owner.imports[-1]
        owner.imports[-1] = Import(last.kind, last.name, line, last.args + tuple(cells[1:]))
