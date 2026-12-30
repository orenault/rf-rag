"""Interactive RF-RAG terminal. Keep the action list visible during each command."""
import asyncio
from functools import partial
from io import StringIO

import click
from prompt_toolkit.application import Application
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, HSplit, Layout, VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.mouse_events import MouseButton, MouseEventType
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import Button, Label, TextArea

from rf_rag.cli.commands.config import config_command
from rf_rag.cli.commands.index import index_command
from rf_rag.cli.commands.search import search_command
from rf_rag.cli.i18n import tr
from rf_rag.cli.menu import COMMANDS, dashboard
from rf_rag.cli.stats import stats_command
from rf_rag.config.settings import settings


STYLE = Style.from_dict({
    "header": "bold fg:#5ce1e6",
    "active": "bold fg:#0a1a25 bg:#67d8e6",
    "button": "fg:#e4edf5 bg:#33465b",
    "button.focused": "bold fg:#0a1a25 bg:#67d8e6",
    "field": "fg:#f2f6ff bg:#25374b",
    "hint": "fg:#94a9bb",
    "error": "fg:#ffad82",
})


class TerminalMenu:
    def __init__(self, port: int):
        self.port = port
        self.workspace = "."
        self.selected = 0
        self.form = None
        self.busy = False
        self.startup = None
        self.status = f"RF-RAG — v{settings.version}  |  {settings.api_host}:{port}"
        self.list = FormattedTextControl(self._rows, focusable=True, show_cursor=False)
        self.field = TextArea(multiline=False, focus_on_click=True, style="class:field")
        self.root = TextArea(multiline=False, focus_on_click=True, style="class:field")
        self.results = TextArea(read_only=True, focus_on_click=True, scrollbar=True)
        self.notice = Label("", style="class:hint")
        self.app = Application(
            layout=Layout(HSplit([
                Label(lambda: self.status, style="class:header", wrap_lines=False),
                Window(self.list, height=len(COMMANDS), dont_extend_height=True),
                self._form(),
                self.notice,
                self.results,
                Label(tr("keys"), style="class:hint"),
            ]), focused_element=self.list),
            key_bindings=self._bindings(), mouse_support=True, full_screen=True, style=STYLE,
        )

    def _rows(self):
        rows = []
        for i, action in enumerate(COMMANDS):
            active = i == self.selected
            label = f"{'›' if active else ' '} {i + 1}  {tr(action)}"
            rows.append(("class:active" if active else "", label.ljust(42), partial(self._click, i)))
            if i + 1 < len(COMMANDS):
                rows.append(("", "\n"))
        return rows

    def _click(self, index, event):
        if (event.event_type == MouseEventType.MOUSE_UP
                and event.button in (MouseButton.LEFT, MouseButton.NONE)):
            self._choose(index)

    def _form(self):
        def button(key, handler):
            label = tr(key)
            return Button(label, handler, width=len(label) + 4, left_symbol=" ", right_symbol=" ")

        search = Condition(lambda: self.form == "search")
        return ConditionalContainer(HSplit([
            VSplit([
                Label(lambda: tr({"index": "root", "url": "source", "search": "query"}[self.form]) + " : ",
                      width=25),
                self.field,
                ConditionalContainer(button("browse", self._browse), Condition(lambda: self.form == "index")),
                ConditionalContainer(button("run", self._submit), ~search),
                ConditionalContainer(button("text", self._submit), search),
                ConditionalContainer(button("semantic_mode", partial(self._submit, "semantic")), search),
            ], padding=1),
            ConditionalContainer(VSplit([Label(tr("root") + " : ", width=25), self.root], padding=1), search),
        ]), Condition(lambda: self.form is not None))

    def _browse(self):
        try:
            from tkinter import TclError, Tk, filedialog
        except ImportError:
            self.notice.text = tr("manual_path")
            return
        try:
            window = Tk()
            window.withdraw()
            try:
                folder = filedialog.askdirectory(parent=window, title=tr("index"), mustexist=True)
            finally:
                window.destroy()
        except TclError:
            self.notice.text = tr("manual_path")
            return
        if folder:
            self.field.buffer.reset(Document(folder))
        self.app.layout.focus(self.field)

    def _bindings(self):
        keys = KeyBindings()
        selecting = Condition(lambda: self.app.layout.has_focus(self.list))
        editing = Condition(lambda: self.app.layout.has_focus(self.field)
                            or self.app.layout.has_focus(self.root))

        @keys.add("up", filter=selecting)
        @keys.add("down", filter=selecting)
        def move(event):
            step = 1 if event.key_sequence[-1].key == "down" else -1
            self.selected = (self.selected + step) % len(COMMANDS)

        @keys.add("enter", filter=selecting)
        def choose(event):
            self._choose(self.selected)

        for i in range(len(COMMANDS)):
            @keys.add(str(i + 1), filter=selecting)
            def shortcut(event, index=i):
                self._choose(index)

        @keys.add("enter", filter=editing)
        def submit(event):
            self._submit()

        @keys.add("tab")
        def next_item(event):
            self.app.layout.focus_next()

        @keys.add("s-tab")
        def previous_item(event):
            self.app.layout.focus_previous()

        @keys.add("escape")
        def back(event):
            if self.form or self.app.layout.has_focus(self.results):
                self._reset()
            else:
                self.app.exit()

        @keys.add("c-c")
        @keys.add("c-d")
        def quit_menu(event):
            self.app.exit()

        return keys

    def _reset(self):
        self.form = None
        self.notice.text = ""
        self.notice.window.style = "class:hint"
        self.app.layout.focus(self.list)

    def _choose(self, index):
        action = COMMANDS[index]
        if self.busy and action != "quit":
            return
        self.selected = index
        self._reset()
        if action == "quit":
            self.app.exit()
        elif action in ("index", "url", "search"):
            self.form = action
            self.field.buffer.reset(Document(self.workspace if action == "index" else ""))
            self.root.buffer.reset(Document(self.workspace))
            self.app.layout.focus(self.field)
        else:
            self._start(action)

    def _submit(self, mode="text"):
        if self.form:
            action = self.form
            self._reset()
            self._start(action, mode)

    def _start(self, action, mode="text"):
        self.busy = True
        self.notice.text = tr("working")
        self.app.create_background_task(self._execute(action, mode))

    async def _execute(self, action, mode):
        # Do not race the initial statistics request with Chroma initialization.
        if self.startup is not None:
            await self.startup
        output = StringIO()
        source = self.field.text.strip()
        root = self.root.text.strip() or self.workspace
        loop = asyncio.get_running_loop()

        def progress(message):
            loop.call_soon_threadsafe(self._progress, message)

        try:
            if action in ("index", "url"):
                self.workspace = await asyncio.to_thread(
                    index_command, "local" if action == "index" else "url",
                    (source or self.workspace) if action == "index" else source,
                    port=self.port, output=output, on_progress=progress,
                )
            elif action == "search":
                await asyncio.to_thread(search_command, source, port=self.port, mode=mode,
                                        root=root if mode == "text" else None, output=output)
            elif action == "stats":
                await asyncio.to_thread(stats_command, self.port, output=output)
            else:
                config_command(port=self.port, output=output)
            content = output.getvalue().rstrip()
        except click.ClickException as exc:
            self.notice.window.style = "class:error"
            content = exc.format_message()
        finally:
            self.notice.text = tr(action)
            self.busy = False
        self.results.buffer.set_document(Document(content, 0), bypass_readonly=True)
        if action in ("index", "url", "stats"):
            await self._refresh()

    def _progress(self, message):
        self.notice.text = message
        self.app.invalidate()

    async def _refresh(self):
        bar = await asyncio.to_thread(dashboard, self.port, compact=True)
        self.status = bar.plain
        self.app.invalidate()

    def run(self):
        def start():
            self.startup = self.app.create_background_task(self._refresh())

        try:
            self.app.run(pre_run=start)
        except EOFError:
            pass


def run_menu(port: int):
    TerminalMenu(port).run()
