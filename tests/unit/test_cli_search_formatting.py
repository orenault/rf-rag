# tests/unit/test_cli_search_formatting.py

from rf_rag.cli.search import format_search_results

def test_format_search_results_does_not_crash(capsys):
    results = [
        {"id": "kw:Log", "score": 0.12, "content": "Logs a message"},
        {"id": "kw:Sleep", "score": 0.34, "content": "Sleeps for time"},
    ]

    format_search_results(results)

    captured = capsys.readouterr()
    assert "Log" in captured.out
    assert "Sleep" in captured.out
