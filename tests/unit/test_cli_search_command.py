import json
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from rf_rag.cli.commands import search
from rf_rag.cli.main import cli

pytestmark = pytest.mark.usefixtures("english_cli")


@pytest.fixture
def connection(monkeypatch):
    client = Mock()
    monkeypatch.setattr(search, "HTTPConnection", client)
    monkeypatch.setattr(search.settings, "api_host", "127.0.0.1")
    response = client.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = b'{"status":"ready","results":[]}'
    return client


def test_search_uses_the_configured_server_and_encodes_the_query(connection, monkeypatch):
    monkeypatch.setattr(search.settings, "api_port", 8001)
    result = CliRunner().invoke(cli, ["search", "Créer + A&B"])
    assert result.exit_code == 0
    assert result.output == "No matching documents.\n"
    connection.assert_called_once_with("127.0.0.1", 8001, timeout=15)
    connection.return_value.request.assert_called_once_with(
        "GET", "/search?q=Cr%C3%A9er+%2B+A%26B"
    )
    connection.return_value.close.assert_called_once()


def test_search_handles_port_limit_and_type(connection):
    response = connection.return_value.getresponse.return_value
    response.read.return_value = json.dumps({
        "status": "ready",
        "results": [{
            "id": "opaque", "score": 0.7354,
            "metadata": {"name": "My Test Case", "type": "testcase", "suite": "suite"},
        }],
    }).encode()
    result = CliRunner().invoke(
        cli, ["search", "My Test Case", "--port", "8001", "--limit", "1", "--doc-type", "testcase"]
    )
    assert result.exit_code == 0
    assert result.output == "1. [testcase] My Test Case (suite) | distance: 0.7354\n"
    connection.assert_called_once_with("127.0.0.1", 8001, timeout=15)
    connection.return_value.request.assert_called_once_with(
        "GET", "/search?q=My+Test+Case&limit=1&doc_type=testcase"
    )


@pytest.mark.parametrize("args", [
    ["  "], ["KW2", "--limit", "0"], ["KW2", "--limit", "51"],
    ["KW2", "--port", "65536"], ["KW2", "--doc-type", "unknown"],
])
def test_invalid_arguments_never_connect(connection, args):
    result = CliRunner().invoke(cli, ["search", *args])
    assert result.exit_code == 2
    connection.assert_not_called()


@pytest.mark.parametrize(("status", "body", "message"), [
    (200, b'{"status":"disabled","results":[]}', "RF_RAG_SEARCH_ENABLED=true"),
    (200, b'{"status":"not_indexed","results":[]}', "POST /index/local"),
    (503, b'{"detail":"Local model unavailable"}', "HTTP 503: Local model unavailable"),
    (200, b"not-json", "Invalid response"),
    (200, b'{"other":"service"}', "Invalid search response"),
    (200, b'{"status":"ready","results":[{}]}', "Invalid search result"),
])
def test_server_errors_are_not_reported_as_empty_results(connection, status, body, message):
    response = connection.return_value.getresponse.return_value
    response.status = status
    response.read.return_value = body
    result = CliRunner().invoke(cli, ["search", "KW2"])
    assert result.exit_code == 1
    assert message in result.stderr
    assert not result.stdout
    connection.return_value.close.assert_called_once()


def test_connection_error_identifies_the_server(connection):
    connection.return_value.request.side_effect = ConnectionRefusedError
    result = CliRunner().invoke(cli, ["search", "KW2", "--port", "8001"])
    assert result.exit_code == 1
    assert "127.0.0.1:8001" in result.stderr
    connection.return_value.close.assert_called_once()


def test_text_mode_uses_server_workspace_and_reports_match_not_distance(connection):
    response = connection.return_value.getresponse.return_value
    response.read.return_value = json.dumps({
        "status": "ready", "mode": "text",
        "results": [{
            "id": "id", "match": "documentation",
            "metadata": {"name": "KW1", "type": "keyword", "parent": "res"},
        }],
    }).encode()
    result = CliRunner().invoke(
        cli, ["search", "resource", "--mode", "text", "--root", r"C:\dev\my tests"]
    )
    assert result.exit_code == 0
    assert result.output == "1. [keyword] KW1 (res) | match: documentation\n"
    connection.return_value.request.assert_called_once_with(
        "GET", "/search?q=resource&mode=text&root=C%3A%5Cdev%5Cmy+tests"
    )


def test_root_without_text_mode_fails_before_connecting(connection):
    result = CliRunner().invoke(cli, ["search", "KW2", "--root", "."])
    assert result.exit_code == 2
    assert "--root requires --mode text" in result.stderr
    connection.assert_not_called()


def test_text_mode_does_not_accept_a_semantic_response(connection):
    result = CliRunner().invoke(cli, ["search", "KW2", "--mode", "text"])
    assert result.exit_code == 1
    assert "Invalid search response" in result.stderr


def test_installed_dependencies_filter(connection):
    runner = CliRunner()
    assert runner.invoke(cli, ["search", "New Page", "--installed-only"]).exit_code == 2
    connection.assert_not_called()
    response = connection.return_value.getresponse.return_value
    response.read.return_value = json.dumps({
        "status": "ready", "mode": "text", "results": [{
            "id": "id", "match": "exact_name",
            "metadata": {"name": "New Page", "type": "keyword", "parent": "Browser",
                         "version": "21.1.1", "availability": {"installation": "installed",
                                                                "installed_version": "21.1.1",
                                                                "dependency_action": "add_import"}},
        }],
    }).encode()
    result = runner.invoke(cli, ["search", "New Page", "--mode", "text", "--catalog", "--installed-only"])
    assert result.exit_code == 0
    assert "Installed · 21.1.1 · Add an import if needed" in result.output
    connection.return_value.request.assert_called_once_with(
        "GET", "/search?q=New+Page&mode=text&include_catalog=true&installed_only=true"
    )
