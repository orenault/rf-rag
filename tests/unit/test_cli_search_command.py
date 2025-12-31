# tests/unit/test_cli_search_command.py

from rf_rag.cli.commands.search import search_command

def test_search_command_does_not_crash(capsys):
    search_command("log")
    out = capsys.readouterr().out
    assert "log" in out.lower()
