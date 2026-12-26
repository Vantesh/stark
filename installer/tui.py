"""Run the synchronous installer off the terminal's event loop."""

from collections import deque
from collections.abc import Callable
from queue import Queue
from typing import ClassVar, override

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.widgets import Input, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from installer import ui


class BackError(Exception):
    pass


class Installer(App[int]):
    CSS = """
    Screen { align: center top; }
    Screen, #panel, #body, RichLog, Static, Input, Input:focus, OptionList, OptionList:focus {
        background: ansi_default; color: ansi_default;
    }
    #panel { max-width: 94; max-height: 28; }
    #brand, #hint { padding: 0 2; height: auto; }
    #brand { text-style: bold; margin-top: 1; }
    #title { text-style: bold; margin: 1 2; }
    #body, RichLog { margin: 0 2; }
    #body { height: 1fr; }
    #body.short { height: auto; max-height: 40vh; }
    OptionList, OptionList:focus { height: auto; max-height: 45vh; border: none; }
    OptionList.single { dock: bottom; }
    OptionList > .option-list--option-highlighted, OptionList > .option-list--option-hover,
    Input > .input--cursor { background: ansi_default; color: ansi_default; text-style: bold reverse; }
    OptionList > .option-list--option-disabled { color: ansi_default; text-style: dim; }
    Input, Input:focus { height: 3; margin: 0 2; border: round ansi_default; }
    #hint { margin: 1 0; }
    #details { height: auto; }
    RichLog { height: 1fr; }
    #title.danger { text-style: bold reverse; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "back", priority=True),
        Binding("ctrl+c,ctrl+q", "quit", priority=True),
        Binding("f2", "logs", priority=True),
    ]

    ENABLE_COMMAND_PALETTE = False

    def __init__(self, workflow: Callable[[], None]):
        super().__init__(ansi_color=True)
        self.workflow = workflow
        self.answers: Queue[str | None] = Queue()
        self.waiting = False
        self.destructive = False
        self.done = False
        self.status = 1
        self.title_line = Static(id="title", markup=False)
        self.details = Static(id="details", markup=False)
        self.menu = OptionList(markup=False)
        self.entry = Input()
        self.logs = RichLog(max_lines=300, wrap=True, min_width=1)
        self.pending: deque[str] = deque(maxlen=300)
        self.hint = Static(id="hint", markup=False)
        self.stages: list[str] = []

    @override
    def compose(self) -> ComposeResult:
        with Vertical(id="panel"):
            yield Static(id="brand")
            yield self.title_line
            with VerticalScroll(id="body"):
                yield self.details
                yield self.menu
            yield self.logs
            yield self.entry
            yield self.hint

    def on_mount(self) -> None:
        self.logs.display = self.entry.display = self.menu.display = False
        self.tick()
        self.set_interval(1, self.tick)
        self.set_interval(0.15, self.flush_output)
        self.start_install()

    def tick(self) -> None:
        self.query_one("#brand", Static).update(
            f"STARK     /     NixOS installer       {ui.elapsed()}"
        )

    @work(thread=True)
    def start_install(self) -> None:
        try:
            self.workflow()
        except BackError:
            pass
        if not self.done:
            self.call_from_thread(self.exit, 1)

    def report(self, message: str, stage: bool = False) -> None:
        # Never block a build on a repaint for each line of output.
        self.pending.append(message[:4096])
        if stage:
            self.call_from_thread(self.progress, message)

    def progress(self, message: str) -> None:
        self.stages.append(message)
        self.title_line.set_class(False, "danger")
        self.title_line.update(message)
        self.details.update("\n".join(f"  ✓  {s}" for s in self.stages[:-1]))

    def flush_output(self) -> None:
        if not self.pending:
            return
        if self.logs.display:
            lines = [self.pending.popleft() for _ in range(len(self.pending))]
            self.logs.write(Text("\n".join(lines)))
        elif not self.waiting and not self.done:
            hint = f"F2 Logs    {self.pending[-1][:60]}"
            if self.hint.content != hint:
                self.hint.update(hint)

    def show_prompt(
        self,
        title: str,
        details: str,
        choices: list[str],
        secret: bool,
        disabled: int,
        danger: bool,
        selected: int,
    ) -> None:
        self.logs.display = False
        body = self.query_one("#body", VerticalScroll)
        body.display = True
        body.set_class(not choices and not danger, "short")
        body.scroll_home(animate=False)
        self.title_line.update(title)
        self.title_line.set_class(danger, "danger")
        self.details.update(details)
        self.menu.clear_options()
        for i, label in enumerate(choices):
            self.menu.add_option(Option(Text(label), disabled=i < disabled))
        self.menu.display = bool(choices)
        self.menu.set_class(len(choices) == 1, "single")
        self.entry.display = not choices
        self.entry.password = secret
        self.entry.value = ""
        if choices:
            self.menu.highlighted = max(disabled, selected)
            self.menu.focus()
        else:
            self.entry.focus()
        if danger:
            action = "Enter Erase and install"
        elif len(choices) > 1:
            action = "↑↓ Choose   Enter Select"
        else:
            action = "Enter Continue"
        self.hint.update(f"{action}    Esc Back    F2 Logs    Ctrl+Q Quit")
        self.waiting = True

    def ask(
        self,
        title: str,
        details: str = "",
        *,
        choices: list[str] | None = None,
        secret: bool = False,
        disabled: int = 0,
        danger: bool = False,
        selected: int = 0,
    ) -> str:
        self.call_from_thread(
            self.show_prompt, title, details, choices or [], secret, disabled, danger, selected
        )
        answer = self.answers.get()
        if answer is None:
            raise BackError
        return answer

    def answer(self, value: str | None) -> None:
        if not self.waiting or self.logs.display:
            return
        self.waiting = False
        self.menu.display = self.entry.display = False
        self.entry.value = ""
        self.query_one("#body").set_class(False, "short")
        self.details.update("")
        self.hint.update("Working…   F2 Logs")
        self.answers.put(value)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.answer(str(event.option_index))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.answer(event.value)

    def action_logs(self) -> None:
        self.logs.display = not self.logs.display
        self.query_one("#body").display = not self.logs.display
        if self.logs.display:
            self.logs.focus()
            self.flush_output()
        elif self.waiting:
            (self.entry if self.entry.display else self.menu).focus()

    @override
    async def action_back(self) -> None:
        if self.logs.display:
            self.action_logs()
        elif self.done:
            self.exit(self.status)
        else:
            self.answer(None)

    @override
    async def action_quit(self) -> None:
        if self.done:
            self.exit(self.status)
        elif self.waiting:
            self.done = True
            self.waiting = False
            self.answers.put(None)
            self.exit(1)

    def finish(self, title: str, details: str, status: int) -> None:
        if self.logs.display:
            self.action_logs()
        self.status = status
        self.done = True
        self.title_line.update(title)
        self.details.update(details)
        self.title_line.set_class(bool(status), "danger")
        self.hint.update("Esc  Exit     F2  Logs")
