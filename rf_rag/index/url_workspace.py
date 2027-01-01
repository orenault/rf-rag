"""Materialize only RF sources, with a stable workspace identity per URL."""
from contextlib import contextmanager
import hashlib
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import stat
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as ZlibError

from rf_rag.fs.file_walker import DEFAULT_EXCLUDES
from rf_rag.index.url_source import RF_SUFFIXES, download


MAX_FILES = 2000
MAX_EXPANDED = 64 * 1024 * 1024
_lock = Lock()
_MARKER = ".rf-rag-source"


class NoSources(ValueError):
    """A valid archive contained no supported sources."""


def _safe_path(name: str) -> PurePosixPath:
    parts = name.rstrip("/").split("/")
    for part in parts:
        if (not part or part in (".", "..") or part.endswith((" ", "."))
                or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
                or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", part.split(".")[0])):
            raise ValueError("Unsafe workspace path.")
    return PurePosixPath(*parts)


def _write_archive(data: bytes, root: Path, *, suffixes=RF_SUFFIXES, names=()) -> None:
    seen = set()
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > MAX_FILES or sum(m.file_size for m in members) > MAX_EXPANDED:
                raise ValueError("Archive exceeds 2000 entries or 64 MiB uncompressed.")
            for member in members:
                path = _safe_path(member.orig_filename)
                if stat.S_ISLNK(member.external_attr >> 16) or member.flag_bits & 1:
                    raise ValueError("Links and encrypted ZIP entries are not supported.")
                if member.is_dir() or (path.suffix.lower() not in suffixes and path.name not in names):
                    continue
                if DEFAULT_EXCLUDES.intersection(path.parts):
                    continue
                if member.compress_type not in (ZIP_DEFLATED, ZIP_STORED):
                    raise ValueError("Only stored and deflated ZIP files are supported.")
                key = str(path).casefold()
                if key in seen:
                    raise ValueError("Duplicate workspace file.")
                seen.add(key)
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as out:
                    out.write(archive.read(member))
    except (BadZipFile, ZlibError, NotImplementedError, FileExistsError, EOFError) as exc:
        raise ValueError("Invalid ZIP archive.") from exc
    if not seen:
        raise NoSources("No Robot Framework sources found in the ZIP archive.")



@contextmanager
def import_workspace(url: str, cache: Path):
    """Stage a complete download before replacing an earlier, managed snapshot."""
    data = download(url)
    name = _safe_path(unquote(urlsplit(url).path.rsplit("/", 1)[-1]))
    cache = cache.expanduser().resolve()
    cache.mkdir(parents=True, exist_ok=True)
    root = cache / hashlib.sha256(url.encode()).hexdigest()
    with TemporaryDirectory(dir=cache) as tmp:
        stage = Path(tmp) / "new"
        stage.mkdir()
        if name.suffix.lower() == ".zip":
            from rf_rag.analysis.profiles import MANIFESTS
            _write_archive(data, stage, suffixes=RF_SUFFIXES | {".feature", ".libspec", ".xml", ".json"},
                           names=MANIFESTS)
        else:
            if not data:
                raise ValueError("Empty remote file.")
            (stage / name).write_bytes(data)
        (stage / _MARKER).write_text(url, encoding="utf-8")

        with _lock:
            backup = Path(tmp) / "previous"
            if root.exists() or root.is_symlink():
                marker = root / _MARKER
                if (root.is_symlink() or not marker.is_file() or marker.is_symlink()
                        or marker.read_text(encoding="utf-8") != url):
                    raise ValueError("Refusing to overwrite an unmanaged directory.")
                root.rename(backup)
            try:
                stage.rename(root)
                yield root
            except BaseException:
                if root.exists():
                    root.rename(stage)
                if backup.exists():
                    backup.rename(root)
                raise
