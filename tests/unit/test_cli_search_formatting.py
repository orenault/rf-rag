import pytest

from rf_rag.cli.search import format_search_results

pytestmark = pytest.mark.usefixtures("english_cli")


def test_format_search_results_keeps_server_order_and_source(capsys):
    results = [
        {
            "id": "opaque-id-1", "score": 1.3303258419,
            "metadata": {
                "type": "keyword", "name": "KW2", "parent": "suite",
                "source": r"C:\dev\my tests\suite.robot",
                "documentation": "First line\nSecond line.",
            },
        },
        {
            "id": "opaque-id-2", "score": 1.075906,
            "metadata": {"type": "keyword", "name": "KW1", "parent": "res"},
        },
    ]
    format_search_results(results)
    assert capsys.readouterr().out.splitlines() == [
        "1. [keyword] KW2 (suite) | distance: 1.3303",
        r"   C:\dev\my tests\suite.robot",
        "   First line Second line.",
        "2. [keyword] KW1 (res) | distance: 1.0759",
    ]


def test_format_search_results_without_metadata(capsys):
    format_search_results([{"id": "kw:Log", "score": 0.0, "content": "Logs a message"}])
    assert capsys.readouterr().out.splitlines() == [
        "1. [document] kw:Log | distance: 0.0000",
        "   Logs a message",
    ]
