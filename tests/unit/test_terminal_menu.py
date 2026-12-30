"""Drive the menu through terminal key and mouse events, without a real display."""
import asyncio
from unittest.mock import Mock

import click
from click.testing import CliRunner
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from rf_rag.cli import terminal
from rf_rag.cli.main import cli
from rf_rag.config.settings import settings


def click_row(row, column=7):
    return f"\x1b[<0;{column};{row}M\x1b[<0;{column};{row}m"


def drive(monkeypatch, *steps):
    monkeypatch.setattr(settings, "language", "fr")
    monkeypatch.setattr("rf_rag.cli.menu.read_stats", lambda *args, **kw: (11, 4))
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        menu = terminal.TerminalMenu(8001)

        async def interact():
            for keys, expected in steps:
                pipe.send_text(keys)
                async with asyncio.timeout(3):
                    while not expected(menu):
                        await asyncio.sleep(.01)
            pipe.send_text(click_row(7))

        async def run():
            async def session():
                async with asyncio.TaskGroup() as group:
                    group.create_task(menu.app.run_async(set_exception_handler=False))
                    group.create_task(interact())

            await asyncio.wait_for(session(), timeout=8)

        asyncio.run(run())
        assert not menu.app.is_running


def test_mouse_reuses_workspace_and_keeps_actions_available(monkeypatch):
    def index(kind, source, *, output, on_progress, port):
        assert (kind, source, port) == ("url", "https://example.org/a.robot", 8001)
        on_progress("Fichiers : 1/1")
        print("1 keyword", file=output)
        return "cache/test suite"

    def search(query, *, port, mode, root, output):
        assert (query, port, mode, root) == ("Login", 8001, "text", "cache/test suite")
        print("Login found", file=output)

    monkeypatch.setattr(terminal, "index_command", index)
    monkeypatch.setattr(terminal, "search_command", search)
    drive(
        monkeypatch,
        (click_row(3), lambda m: m.form == "url"),
        ("https://example.org/a.robot\r", lambda m: "1 keyword" in m.results.text),
        (click_row(4), lambda m: m.form == "search" and m.root.text == "cache/test suite"),
        ("Login\r", lambda m: "Login found" in m.results.text),
        (click_row(6), lambda m: "API: 127.0.0.1:8001" in m.results.text),
    )


def test_arrow_selection_and_escape_return_to_the_menu(monkeypatch):
    drive(
        monkeypatch,
        ("\x1b[B\x1b[B\r", lambda m: m.form == "search"),
        ("\x1b", lambda m: m.form is None),
        ("\x1b[A\x1b[A\r", lambda m: m.form == "index"),
        ("\x1b", lambda m: m.form is None),
        ("5", lambda m: "Langue: fr" in m.results.text),
    )


def test_menu_is_still_usable_after_an_error(monkeypatch):
    monkeypatch.setattr(terminal, "stats_command", Mock(side_effect=click.ClickException("offline")))
    drive(
        monkeypatch,
        (click_row(5), lambda m: "offline" in m.results.text),
        (click_row(6), lambda m: "Langue: fr" in m.results.text),
    )


def test_tty_menu_uses_the_terminal_with_the_requested_port(monkeypatch):
    run = Mock()
    monkeypatch.setattr(terminal, "run_menu", run)
    monkeypatch.setattr(click, "get_text_stream", lambda name: Mock(isatty=lambda: True))
    result = CliRunner().invoke(cli, ["menu", "--port", "8001"])
    assert result.exit_code == 0, result.output
    run.assert_called_once_with(8001)
