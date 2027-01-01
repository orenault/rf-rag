"""Local workspace browser. The API-backed search command remains independent."""
import json
from pathlib import Path
import re
from functools import partial

import click
from prompt_toolkit.application import Application
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.widgets import Label, TextArea

from rf_rag import open_workspace
from rf_rag.analysis.explorer import KINDS
from rf_rag.cli.i18n import tr
from rf_rag.cli.terminal import STYLE


def _text(value):
    # Source files may contain terminal controls or embedded newlines.
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(value))


def _label(row):
    if row["kind"] == "suite":
        return _text(f'{row["name"]}   ·   {row["source"]}   ·   {row.get("test_count", 0)} {tr("kind_testcase")}')
    location = row["version"] or f'{row["source"]}:{row["line"] or "–"}'
    alias = " / " + row["alias"] if row.get("alias") else ""
    return _text(f'{row["name"]}{alias}   ·   {row["parent"]} / {location}   ·   {row["usages"]} {tr("uses")}')


def _details(data):
    n = data["definition"]
    lines = [_label({**n, "usages": len(data["usages"]), "test_count": len(data.get("members", ()))}), "",
             _text("    ".join([n["name"], *n["arguments"]])), _text(n["documentation"])]
    if "members" in data:
        lines.append(f"\n{tr('kind_testcase')} ({len(data['members'])})")
        lines.extend(_text(f"  {n['name']} · {n['source']}:{n['line']}") for n in data["members"])
    for label, rows in (("calls", data["calls"]), ("uses", data["usages"]), ("affected", data["tests"])):
        if not rows:
            continue
        lines.append(f"\n{tr(label)} ({len(rows)})")
        for item in rows:
            node = item.get("test") or item.get("definition")
            name = node["name"] if node else item["name"]
            source = (node or n)["source"]
            line = item.get("line") or (node or n)["line"] or "–"
            lines.append(_text(f"  {name} · {source}:{line}"))
    return "\n".join(lines)


class Browser:
    """Keep the live query, the selected result and the detail view separate."""
    size = 10

    def __init__(self, explorer, query="", kind="all", library=""):
        self.explorer = explorer
        self.kind, self.library = kind, library
        self.offset = self.cursor = 0
        self.detail = False
        self.field = TextArea(text=query, multiline=False, style="class:field", focus_on_click=True)
        self.field.buffer.on_text_changed += lambda _: self.refresh()
        self.rows = FormattedTextControl(self._rows, show_cursor=False)
        self.info = TextArea(read_only=True, scrollbar=True, focus_on_click=True)
        self.refresh()
        showing = Condition(lambda: self.detail)
        self.app = Application(
            layout=Layout(HSplit([
                Label("RF-RAG   ·   " + _text(explorer.graph.root), style="class:header", wrap_lines=False),
                ConditionalContainer(self.field, ~showing),
                Label(self._status, style="class:hint", wrap_lines=False),
                ConditionalContainer(Window(self.rows, wrap_lines=False), ~showing),
                ConditionalContainer(self.info, showing),
                Label(lambda: tr("detail_keys" if self.detail else "browse_keys"), style="class:hint"),
            ]), focused_element=self.field), key_bindings=self._bindings(), mouse_support=True,
            full_screen=True, style=STYLE,
        )

    def refresh(self, offset=0):
        self.offset, self.cursor = offset, 0
        self.page = self.explorer.search(self.field.text, kind=self.kind, library=self.library,
                                         offset=offset, limit=self.size)

    def _status(self):
        total = self.page["total"]
        current = f"{self.offset+1}–{self.offset+len(self.page['items'])} / {total}" if total else "0"
        return f"{tr('kind_' + self.kind)}  ·  {_text(self.library or tr('all_libraries'))}  ·  {current}"

    def _rows(self):
        rows = []
        for i, item in enumerate(self.page["items"]):
            active = i == self.cursor
            rows.append(("class:active" if active else "", (" › " if active else "   ") + _label(item),
                         partial(self._click, i)))
            rows.append(("", "\n"))
        return rows or [("class:hint", tr("empty"))]

    def _click(self, index, event):
        if event.event_type == MouseEventType.MOUSE_UP:
            self.cursor = index
            self.open()

    def open(self):
        if self.page["items"]:
            ident = self.page["items"][self.cursor]["id"]
            self.info.text = _details(self.explorer.graph.context(ident))
            self.detail = True
            self.app.layout.focus(self.info)

    def _bindings(self):
        keys = KeyBindings()
        browsing = Condition(lambda: not self.detail)

        @keys.add("up", filter=browsing)
        @keys.add("down", filter=browsing)
        def move(event):
            step = 1 if event.key_sequence[-1].key == "down" else -1
            if self.page["items"]:
                self.cursor = (self.cursor + step) % len(self.page["items"])

        @keys.add("pageup", filter=browsing)
        @keys.add("pagedown", filter=browsing)
        def page(event):
            step = 1 if event.key_sequence[-1].key == "pagedown" else -1
            offset = self.offset + self.size * step
            if 0 <= offset < self.page["total"]:
                self.refresh(offset)

        @keys.add("f2", filter=browsing)
        def change_kind(event):
            self.kind = KINDS[(KINDS.index(self.kind) + 1) % len(KINDS)]
            if self.kind in {"testcase", "suite"}:
                self.library = ""
            self.refresh()

        @keys.add("f3", filter=browsing)
        def change_library(event):
            choices = ["", *self.explorer.libraries]
            self.library = choices[(choices.index(self.library) + 1) % len(choices)]
            if self.kind in {"testcase", "suite"}:
                self.kind = "all"
            self.refresh()

        @keys.add("enter", filter=browsing)
        def choose(event):
            self.open()

        @keys.add("escape")
        def back(event):
            if self.detail:
                self.detail = False
                self.app.layout.focus(self.field)
            else:
                self.app.exit()

        @keys.add("c-c")
        @keys.add("c-d")
        def leave(event):
            self.app.exit()

        return keys


@click.command("browse", help="Explore a local workspace without the HTTP server or a model.")
@click.argument("root", required=False, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--demo", is_flag=True)
@click.option("--query", default="")
@click.option("--kind", type=click.Choice(KINDS), default="all")
@click.option("--library", default="")
@click.option("--json", "as_json", is_flag=True, help="Return a single page instead of opening the terminal.")
@click.option("--offset", type=click.IntRange(min=0), default=0)
@click.option("--limit", type=click.IntRange(1, 50), default=30)
def browse(root, demo, query, kind, library, as_json, offset, limit):
    if demo and root:
        raise click.UsageError("Choose a workspace or --demo, not both.")
    try:
        explorer = open_workspace(root or ".", demo=demo)
    except (ValueError, OSError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    if library:
        library = next((name for name in explorer.libraries if name.casefold() == library.casefold()), library)
    if as_json or not click.get_text_stream("stdin").isatty() or not click.get_text_stream("stdout").isatty():
        page = explorer.search(query, kind=kind, library=library, offset=offset, limit=limit)
        if as_json:
            click.echo(json.dumps(page, ensure_ascii=False))
        else:
            for row in page["items"]:
                click.echo(_label(row))
            click.echo(f"{len(page['items'])} / {page['total']}")
        return
    if library and library not in explorer.libraries:
        raise click.ClickException(f"{tr('libraries')}: {_text(library)}")
    if offset or limit != 30:
        raise click.UsageError("Use --json with --offset or --limit.")
    Browser(explorer, query, kind, library).app.run()
