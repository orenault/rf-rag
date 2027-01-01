"""Portable read-only library snapshots. Importing JSON never imports the library."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal
import tempfile

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rf_rag.core.keyword_names import keyword_key


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Translation(Record):
    language: str = Field(pattern=r"^[a-z]{2,3}(-[a-z0-9]{2,8})*$")
    version: str = Field(min_length=1)
    name: str = Field(min_length=1)
    doc: str = ""
    digest: str | None = None
    source_doc_sha256: str | None = None


class Entry(Record):
    name: str = Field(min_length=1)
    method: str | None = Field(default=None, min_length=1)
    args: tuple[str, ...] = ()
    doc: str = ""
    deprecated: bool = False
    translations: tuple[Translation, ...] = ()

    @property
    def key(self):
        return keyword_key(self.method or self.name)

    def label(self, locale: str):
        return next((t.name for t in self.translations if t.language == locale), self.name)


class Catalog(Record):
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    keywords: tuple[Entry, ...] = Field(min_length=1)
    source: str = ""
    package: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
    digest: str = ""
    origin: Literal["libdoc", "static"] = "libdoc"

    @model_validator(mode="after")
    def check_identity(self):
        keys = set()
        names = set()
        for kw in self.keywords:
            if not kw.key or kw.key in keys:
                raise ValueError(f"Duplicate or empty keyword identity: {kw.name}")
            keys.add(kw.key)
            languages = set()
            for lang, name in [("", kw.name), *((t.language, t.name) for t in kw.translations)]:
                label = lang, keyword_key(name)
                if not label[1] or label in names or lang in languages:
                    raise ValueError(f"Ambiguous keyword label: {name} ({lang})")
                names.add(label)
                languages.add(lang)
        return self

    def summary(self):
        return {"name": self.name, "version": self.version, "source": self.source,
                "package": self.package, "origin": self.origin, "keywords": len(self.keywords), "languages": sorted({
                    f"{t.language}@{t.version}" for kw in self.keywords for t in kw.translations
                })}


@dataclass(frozen=True)
class Bundle:
    language: str
    version: str
    file: Path


def _read(file: Path):
    if file.stat().st_size > 32 * 1024 * 1024:
        raise ValueError(f"File too large: {file.name}")
    raw = file.read_bytes()
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {file.name}")
    return data, sha256(raw).hexdigest()


def _arg(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("repr"), str):
        return value["repr"]
    raise ValueError("Expected a string or a Libdoc argument with repr.")


def from_json(file: Path, version: str | None = None, bundles: tuple[Bundle, ...] = ()):
    data, digest = _read(file)
    if str(data.get("type", "LIBRARY")).upper() != "LIBRARY":
        raise ValueError("Expected a Libdoc library, not a resource.")
    return _convert(data, digest, file.name, version, bundles)


def _convert(data, digest, source, version, bundles):
    declared = data.get("version")
    if version and declared and declared != version:
        raise ValueError(f"Version mismatch: input declares {declared}.")
    if not (version or declared):
        raise ValueError("The export has no version. Specify --version.")
    rows = data.get("keywords")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Expected a keywords array.")
    entries = []
    for row in rows:
        args = row.get("args", row.get("arguments", []))
        if not isinstance(args, list):
            raise ValueError("Expected an argument list.")
        doc = row.get("doc", row.get("documentation", "")) or ""
        if not isinstance(doc, str):
            raise ValueError("Expected a text description.")
        entries.append(Entry(name=row.get("name"), method=row.get("method"),
                             args=tuple(map(_arg, args)), doc=doc,
                             deprecated=row.get("deprecated", doc.startswith("*DEPRECATED"))))
    by_key = {}
    for i, kw in enumerate(entries):
        for key in {kw.key, keyword_key(kw.name)}:
            by_key.setdefault(key, []).append(i)
    for bundle in bundles:
        mapping, translation_digest = _read(bundle.file)
        count = 0
        for key, value in mapping.items():
            if key.startswith("__"):
                continue
            if isinstance(value, str):
                value = {"name": value}
            if not isinstance(value, dict):
                raise ValueError(f"Invalid translation: {key}")
            matches = by_key.get(keyword_key(key), [])
            if len(matches) != 1:
                raise ValueError(f"No unique keyword for translation key {key!r}. Supply an explicit method.")
            i = matches[0]
            kw = entries[i]
            translated = Translation(language=bundle.language.lower().replace("_", "-"),
                                     version=bundle.version, name=value.get("name"),
                                     doc=value.get("doc") or "", digest=translation_digest,
                                     source_doc_sha256=value.get("sha256"))
            entries[i] = kw.model_copy(update={"translations": (*kw.translations, translated)})
            count += 1
        if not count:
            raise ValueError("Empty translation bundle.")
    return Catalog(name=data.get("name"), version=version or declared, source=source,
                   digest=digest, keywords=entries)


def from_spec(file: Path, version=None, bundles=()):
    """Read an exported Libdoc; never import a Python module from the document."""
    if file.suffix.lower() not in {".xml", ".libspec"}:
        return from_json(file, version, bundles)
    import re
    from xml.etree import ElementTree as etree

    if file.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("File too large.")
    raw = file.read_bytes()
    text = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I) or "\x00" in text:
        raise ValueError("XML declarations of entities are not supported.")
    try:
        root = etree.fromstring(text)
    except etree.ParseError as exc:
        raise ValueError("Invalid Libdoc XML.") from exc
    if root.tag != "keywordspec" or root.get("type", "LIBRARY").upper() != "LIBRARY":
        raise ValueError("Expected a Libdoc library.")
    rows = []
    for kw in root.findall("keywords/kw") or root.findall("kw"):
        args = [a.get("repr") or a.text or a.findtext("name") for a in kw.findall("arguments/arg")]
        rows.append(dict(name=kw.get("name"), args=args, doc=kw.findtext("doc") or ""))
    data = dict(name=root.get("name"), version=root.findtext("version"), keywords=rows)
    return _convert(data, sha256(raw).hexdigest(), file.name, version, bundles)


def read_bundle(file: Path):
    data, _ = _read(file)
    if data.get("format") != "rf-rag/catalog-v1" or not isinstance(data.get("libraries"), list):
        raise ValueError("Expected a portable RF-RAG catalog.")
    items = [Catalog.model_validate(c) for c in data["libraries"]]
    if not items or len({(c.name.casefold(), c.version) for c in items}) != len(items):
        raise ValueError("Empty catalog or duplicate library versions.")
    return items


def load(directory: Path) -> list[Catalog]:
    directory = directory.expanduser()
    if not directory.exists():
        return []
    if not directory.is_dir():
        raise ValueError("The catalog path must be a directory.")
    result = []
    seen = set()
    for path in sorted(directory.glob("*.snapshot.json")):
        if path.is_symlink():
            raise ValueError("Symlinks are not supported in the catalog.")
        catalog = Catalog.model_validate_json(path.read_bytes())
        identity = catalog.name.casefold(), catalog.version
        if identity in seen:
            raise ValueError(f"Duplicate catalog: {catalog.name} {catalog.version}")
        seen.add(identity)
        result.append(catalog)
    return sorted(result, key=lambda lib: (lib.name.casefold(), lib.version))


def snapshot_path(directory, catalog):
    identity = json.dumps([catalog.name.casefold(), catalog.version]).encode()
    return directory.expanduser() / (sha256(identity).hexdigest() + ".snapshot.json")


def save(directory: Path, catalog: Catalog):
    """Publish a complete file atomically, never overwrite a different snapshot."""
    directory = directory.expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    target = snapshot_path(directory, catalog)
    handle = tempfile.NamedTemporaryFile(dir=directory, delete=False)
    temp = Path(handle.name)
    try:
        with handle:
            handle.write(catalog.model_dump_json().encode("utf-8"))
        try:
            target.hardlink_to(temp)
        except FileExistsError:
            if target.is_symlink():
                raise ValueError("Symlinks are not supported in the catalog.")
            prior = Catalog.model_validate_json(target.read_bytes())
            if prior.origin == "static" and catalog.origin == "libdoc" and prior.package == catalog.package:
                # A verified Libdoc may replace its own provisional AST snapshot, never the reverse.
                temp.replace(target)
            elif prior.keywords != catalog.keywords or prior.origin != catalog.origin or prior.package != catalog.package:
                raise ValueError("This library version already exists with different content.")
    finally:
        temp.unlink(missing_ok=True)


def select(catalogs, name, version):
    matches = [c for c in catalogs if c.name.casefold() == name.casefold() and c.version == version]
    if len(matches) != 1:
        raise ValueError(f"Unknown catalog: {name} {version}")
    return matches[0]


def changes(old: Catalog, new: Catalog):
    before = {k.key: k for k in old.keywords}
    after = {k.key: k for k in new.keywords}
    for key in sorted(before.keys() | after.keys()):
        left, right = before.get(key), after.get(key)
        if left is None:
            reasons = ["added"]
        elif right is None:
            reasons = ["removed"]
        else:
            reasons = [reason for reason, changed in (
                ("renamed", left.name != right.name), ("signature", left.args != right.args),
                ("deprecated", left.deprecated != right.deprecated), ("documentation", left.doc != right.doc),
                ("translation", {(t.language, t.name, t.doc) for t in left.translations}
                 != {(t.language, t.name, t.doc) for t in right.translations}),
            ) if changed]
        if reasons:
            yield key, left, right, reasons
