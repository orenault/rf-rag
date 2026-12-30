import hashlib
import io
import tarfile
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from rf_rag.cli.main import cli
from rf_rag.embeddings import prepare_model


@pytest.fixture
def model(tmp_path, monkeypatch):
    target = tmp_path / "cache" / "onnx"
    monkeypatch.setattr(prepare_model.settings, "embeddings_model", target)
    monkeypatch.setattr(prepare_model, "urlopen", Mock(side_effect=AssertionError("Unexpected download")))
    return target


def test_install_requires_one_explicit_source(model, tmp_path):
    archive = tmp_path / "onnx.tar.gz"
    archive.touch()
    for args in ([], ["--archive", str(archive), "--download"]):
        result = CliRunner().invoke(cli, ["prepare-model", *args])
        assert result.exit_code == 2
        assert "Choose exactly one" in result.output
    assert not model.exists()
    prepare_model.urlopen.assert_not_called()


def test_reject_invalid_archive_without_installing(model, tmp_path):
    archive = tmp_path / "onnx.tar.gz"
    archive.write_bytes(b"not the verified archive")
    result = CliRunner().invoke(cli, ["prepare-model", "--archive", str(archive)])
    assert result.exit_code == 1
    assert "SHA-256 mismatch" in result.output
    assert not model.exists()
    prepare_model.urlopen.assert_not_called()


def test_install_verified_archive_and_preserve_existing_model(model, tmp_path, monkeypatch):
    archive = tmp_path / "onnx.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in prepare_model.FILES:
            member = tarfile.TarInfo(f"onnx/{name}")
            member.size = len(name)
            tar.addfile(member, io.BytesIO(name.encode()))
    monkeypatch.setattr(prepare_model, "SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
    runner = CliRunner()
    result = runner.invoke(cli, ["prepare-model", "--archive", str(archive)])
    assert result.exit_code == 0, result.output
    assert {file.name for file in model.iterdir()} == set(prepare_model.FILES)
    assert (model / "model.onnx").read_bytes() == b"model.onnx"
    result = runner.invoke(cli, ["prepare-model", "--download"])
    assert result.exit_code == 1
    assert "no files replaced" in result.output
    prepare_model.urlopen.assert_not_called()
