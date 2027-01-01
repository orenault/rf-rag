"""Robot Framework syntax as passive reference data, independent of UI and library translations."""
from functools import lru_cache
from importlib.resources import files
import json


@lru_cache(maxsize=1)
def _reference():
    path = files("rf_rag").joinpath("data", "reference", "languages.json")
    return json.loads(path.read_text(encoding="utf-8"))["languages"]


def _key(value):
    return "".join(value.casefold().replace("-", "").split())


@lru_cache(maxsize=1)
def _aliases():
    return {_key(alias): code for code, spec in _reference().items() for alias in (code, spec["name"])}


def language_codes(lines, defaults=(), *, strict=False):
    """Read repeated preamble declarations. Never load a module named in a project."""
    names = list(defaults)
    for line in lines:
        line = line.strip()
        if line.startswith("***"):
            break
        if line.casefold().startswith("language:"):
            names.append(line.partition(":")[2].strip())
    codes = {}
    for value in names:
        code = _aliases().get(_key(value))
        if code:
            codes[code] = None
        elif strict:
            raise ValueError("Use built-in Robot Framework language codes or names.")
    codes["en"] = None
    return tuple(codes)


def syntax(codes):
    """Translate only the section and setting names that the RF parser handles."""
    headers = {}
    settings = {}
    for code in codes:
        spec = _reference()[code]
        # A word can mean both a section and an inline setting (e.g. Korean 설정).
        for name, value in {**spec["headers"], **spec["aliases"]}.items():
            headers[name.casefold()] = value
        for name, value in spec["settings"].items():
            settings[name.casefold()] = value
            settings["[" + name.casefold() + "]"] = "[" + value + "]"
    return headers, settings


@lru_cache(maxsize=128)
def _prefixes(codes):
    # The longest possible prefix is tried first. Shorter overlapping ones
    # remain candidates when that keyword cannot be found.
    prefixes = {}
    for code in codes:
        for phase, variants in _reference()[code]["prefixes"].items():
            for value in variants:
                prefixes.setdefault(value.casefold(), (phase, code))
    return sorted(prefixes.items(), key=lambda item: -len(item[0]))


def bdd_candidates(name, codes):
    """Yield the original spelling, semantic phase, language and keyword candidate."""
    lowered = name.casefold()
    for prefix, (phase, code) in _prefixes(codes):
        end = len(prefix)
        if lowered.startswith(prefix) and name[end:end+1].isspace():
            yield name[:end], phase, code, name[end:].lstrip()
