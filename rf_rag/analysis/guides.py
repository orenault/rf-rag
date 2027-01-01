"""Explicit, passive Markdown references. No rendering, URL fetching or agent instructions."""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from .catalog import Record
from .graph import _id

MAX_BYTES = 512 * 1024


class Guide(Record):
    name: str = Field(min_length=4, max_length=180)
    source: str = Field(default="", max_length=1024)
    rf_version: str = Field(default="", pattern=r"^(?:\d+\.\d+(?:\.\d+)?)?$", max_length=24)
    text: str = Field(min_length=1, max_length=MAX_BYTES)

    @model_validator(mode="after")
    def check(self):
        if not re.fullmatch(r"[^/\\:\x00-\x1f]+\.md", self.name, re.I):
            raise ValueError("Choose a Markdown file (.md).")
        if self.source:
            url = urlsplit(self.source)
            if url.scheme != "https" or not url.hostname or url.username or url.password or url.query:
                raise ValueError("Use a public HTTPS source without credentials or query parameters.")
        if "\x00" in self.text or len(self.text.encode()) > MAX_BYTES:
            raise ValueError("Expected UTF-8 text up to 512 KiB.")
        return self

    @property
    def id(self):
        return _id("guide", self.source or self.name, self.rf_version)

    def sections(self):
        # Keep fenced code in its section; never evaluate links, macros or HTML.
        heading, start, body, fence = self.name, 1, [], ""
        for line, text in enumerate(self.text.splitlines(), 1):
            marker = re.match(r"^\s*(`{3,}|~{3,})", text)
            if marker:
                if not fence:
                    fence = marker[1]
                elif marker[1].startswith(fence):
                    fence = ""
            title = None if fence else re.match(r"^#{1,6}\s+(.+)", text)
            if title:
                if body and any(s.strip() for s in body):
                    yield self._section(heading, start, body)
                heading, start, body = title[1].strip(), line, []
            body.append(text)
        if body:
            yield self._section(heading, start, body)

    def _section(self, heading, line, body):
        return dict(id=_id("section", self.id, line), guide_id=self.id, name=heading,
                    parent=self.name, source=self.source or self.name, version=self.rf_version or None,
                    kind="guide", line=line, documentation="\n".join(body), translations=[],
                    digest=sha256(self.text.encode()).hexdigest(), trust="reference_only")


def _directory(root):
    directory = root.expanduser() / "guides"
    if directory.is_symlink():
        raise ValueError("Unexpected guide directory.")
    return directory


def save_guide(root, guide):
    folder = _directory(root)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / (guide.id + ".json")
    if file.is_symlink():
        raise ValueError("Unexpected guide file.")
    with NamedTemporaryFile(dir=folder, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(guide.model_dump_json().encode())
    try:
        temp.replace(file)
    finally:
        temp.unlink(missing_ok=True)
    return dict(id=guide.id, name=guide.name, source=guide.source, version=guide.rf_version,
                sections=sum(1 for _ in guide.sections()))


def read_guides(root):
    rows = {}
    for file in sorted(_directory(root).glob("*.json")):
        if file.is_symlink() or file.stat().st_size > 4 * MAX_BYTES:
            raise ValueError("Invalid guide file.")
        guide = Guide.model_validate_json(file.read_bytes())
        if file.stem != guide.id:
            raise ValueError("Invalid guide id.")
        for row in guide.sections():
            rows[row["id"]] = row
    return rows
