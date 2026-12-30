import json
from string import Formatter
from unittest.mock import MagicMock, Mock

import pytest
from click.testing import CliRunner

from rf_rag.cli import client, i18n
from rf_rag.cli.commands import search
from rf_rag.cli.main import cli
from rf_rag.config.settings import settings

pytestmark = pytest.mark.usefixtures("english_cli")


@pytest.fixture
def connection(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(client, "HTTPConnection", mock)
    monkeypatch.setattr(search, "HTTPConnection", mock)
    response = mock.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({
        "standard_libraries": {"count": 11},
        "index": {"enabled": True, "documents": 4},
    }).encode()
    return mock


def test_catalogues_cover_identical_messages_and_placeholders():
    def fields(text):
        return {key for _, key, *_ in Formatter().parse(text) if key}

    default = i18n._read("en")
    for lang in ("fr", "de"):
        translated = i18n._read(lang)
        assert translated.keys() == default.keys()
        for key in default:
            assert translated[key] and fields(default[key]) == fields(translated[key])


@pytest.mark.parametrize(("language", "label"), [
    ("fr-FR", "Rechercher"), ("de", "Suchen"), ("en", "Search"), ("es", "Search"),
])
def test_menu_uses_language_and_live_stats(connection, monkeypatch, language, label):
    monkeypatch.setattr(settings, "language", language)
    result = CliRunner().invoke(cli, ["menu", "--port", "8001"], input="quit\n")
    assert result.exit_code == 0, result.output
    assert label in result.output and "RF-RAG — v" + settings.version in result.output
    assert "8001" in result.output and "11" in result.output and "4" in result.output
    connection.return_value.request.assert_called_once_with("GET", "/stats?index=true")
    connection.return_value.close.assert_called_once()


@pytest.mark.parametrize("data", [None, {"search": "Chercher"}, {"search": ""}])
def test_missing_translation_falls_back_to_english(monkeypatch, data):
    original = i18n._read

    def read(language):
        if language == "en":
            return original(language)
        if data is None:
            raise FileNotFoundError
        return data

    monkeypatch.setattr(settings, "language", "fr")
    monkeypatch.setattr(i18n, "_read", read)
    i18n._catalog.cache_clear()
    try:
        assert i18n.tr("quit") == "Quit"
        assert i18n.tr("search") == ("Chercher" if data and data["search"] else "Search")
    finally:
        i18n._catalog.cache_clear()



def test_menu_is_usable_with_no_server(connection, monkeypatch):
    monkeypatch.setattr(settings, "language", "fr")
    connection.return_value.request.side_effect = ConnectionRefusedError
    result = CliRunner().invoke(cli, ["menu"], input="4\n5\nping\nhelp\nexit\n")
    assert result.exit_code == 0, result.output
    assert "Serveur indisponible" in result.output
    assert "Langue: fr" in result.output and "/ping" in result.output
    assert "RF-RAG est inaccessible" in result.output


@pytest.mark.parametrize(("kind", "param", "value"), [
    ("local", "root", r"C:\démo\mes tests"),
    ("url", "url", "https://example.org/project.zip"),
])
def test_index_command_uses_the_server_and_reads_terminal_event(connection, kind, param, value):
    conn = connection.return_value
    conn.getresponse.return_value.__iter__ = Mock(return_value=iter([
        b'{"phase":"scan"}', b'{"phase":"files","current":1,"total":1}',
        b'{"result":{"root":"sample","keywords_indexed":3,"testcases_indexed":1}}',
    ]))
    result = CliRunner().invoke(cli, ["index", kind, value, "--port", "8001"])
    assert result.exit_code == 0, result.output
    assert "Keywords: 3" in result.output and "sample" in result.output
    args = conn.request.call_args.args
    assert args[:2] == ("POST", f"/index/{kind}?progress=true")
    assert json.loads(args[2]) == {param: value}
    conn.close.assert_called_once()


@pytest.mark.parametrize("event", [
    b'{"phase":"scan"}', b'{"result":{}}', b'{"error":"Bad archive","status":422}', b"bad-json",
])
def test_failed_or_interrupted_stream_is_not_a_success(connection, event):
    conn = connection.return_value
    conn.getresponse.return_value.__iter__ = Mock(return_value=iter([event]))
    result = CliRunner().invoke(cli, ["index", "local"])
    assert result.exit_code == 1, result.output
    assert "Keywords:" not in result.output
    conn.close.assert_called_once()


def test_invalid_url_is_rejected_before_contacting_the_server(connection):
    result = CliRunner().invoke(cli, ["index", "url", "http://localhost/kw.robot"])
    assert result.exit_code == 2
    connection.assert_not_called()



def test_menu_reuses_the_imported_directory_for_text_search(connection, monkeypatch):
    monkeypatch.setattr(settings, "language", "fr")
    conn = connection.return_value
    remote = conn.getresponse.return_value
    stats = remote.read.return_value
    remote.read.side_effect = [stats, stats, b'{"mode":"text","status":"ready","results":[]}']
    remote.__iter__ = Mock(return_value=iter([
        b'{"phase":"download"}',
        b'{"result":{"root":"cache/My Suite","keywords_indexed":1,"testcases_indexed":0}}',
    ]))
    result = CliRunner().invoke(cli, ["menu"], input="2\nhttps://example.org/a.robot\n3\nLogin\n\n\n6\n")
    assert result.exit_code == 0, result.output
    assert "Mots-clés : 1" in result.output and "Aucun document trouvé." in result.output
    assert conn.request.call_args.args == ("GET", "/search?q=Login&mode=text&root=cache%2FMy+Suite")


def test_config_does_not_connect_to_a_server_or_llm(connection, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "local")
    monkeypatch.setattr(settings, "llm_model", "example")
    result = CliRunner().invoke(cli, ["config"])
    assert result.exit_code == 0
    assert "LLM (configuration only): local" in result.output and "example" in result.output
    connection.assert_not_called()
