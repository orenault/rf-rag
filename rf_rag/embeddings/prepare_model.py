"""Install a verified MiniLM model only on explicit user request."""

import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
from urllib.request import urlopen

import click

from rf_rag.config.settings import settings


URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
FILES = (
    "model.onnx", "tokenizer.json", "config.json", "vocab.txt",
    "tokenizer_config.json", "special_tokens_map.json",
)


def _install(archive: Path | None, target: Path) -> None:
    if target.exists() or target.is_symlink():
        raise click.ClickException(f"Destination already exists; no files replaced: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp)
        if archive is None:
            archive = folder / "onnx.tar.gz"
            click.echo(f"Downloading {URL}")
            with urlopen(URL, timeout=90) as response, archive.open("wb") as out:
                shutil.copyfileobj(response, out)

        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
                raise click.ClickException("SHA-256 mismatch; model not installed.")

        # Copy only the expected regular files, never archive paths or links.
        staged = folder / "model"
        staged.mkdir()
        with tarfile.open(archive, "r:gz") as tar:
            for name in FILES:
                member = tar.getmember(f"onnx/{name}")
                if not member.isfile():
                    raise click.ClickException(f"Unexpected archive entry: {name}")
                with tar.extractfile(member) as source, (staged / name).open("wb") as out:
                    shutil.copyfileobj(source, out)
        staged.rename(target)


@click.command("prepare-model", help="Install the local ONNX MiniLM model for semantic search.")
@click.option("--download", is_flag=True, help="Explicitly download the verified archive over HTTPS.")
@click.option("--archive", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Install from a local onnx.tar.gz without network access.")
def prepare_model(download: bool, archive: Path | None) -> None:
    if download == (archive is not None):
        raise click.UsageError("Choose exactly one of --download or --archive.")
    target = settings.embeddings_model.expanduser().absolute()
    try:
        _install(archive, target)
    except (OSError, tarfile.TarError, KeyError) as exc:
        raise click.ClickException(f"Model installation failed: {exc}") from exc
    click.echo(f"Verified MiniLM model: {target}")
