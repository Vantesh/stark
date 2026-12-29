import asyncio
import os
import stat
import subprocess
import sys
from collections import Counter
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import islice
from pathlib import Path
from threading import Event
from typing import ClassVar, override

from rich.filesize import decimal
from rich.syntax import Syntax
from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Footer, Input, OptionList, Static, Tab, Tabs

from . import keep, stark, storage

TABS = ("Files", "History")
TREE_LIMIT = 100
TREE_DEPTH = 8
PREVIEW_BYTES = 4096
NEXT_BOOT = "Build with ‘stark boot’ → Restart → Reopen Stark → Press R to restore"
FILTERS = {
    "clears": "Temporary",
    "pending": "Pending",
    "persistent": "Kept",
    "unverified": "Unverified",
    "generated": "Generated",
}
LOCATIONS = {
    Path(".config"): "Settings",
    Path(".local/share"): "Data",
    Path(".local/state"): "State",
}


@dataclass(frozen=True)
class FileRow:
    name: str
    info: str
    folder: bool
    selectable: bool = False
    label: str = ""


@dataclass(frozen=True)
class HistoryRow:
    number: int
    previous: int | None
    info: str
    tag: str
    label: str

    @property
    def name(self) -> str:
        return str(self.number)


Row = FileRow | HistoryRow


def home_row(entry: storage.Entry, label: str = "") -> FileRow:
    name = str(entry.relative)
    if entry.blocked or entry.outcome != "clears":
        return FileRow(
            name,
            entry.blocked or entry.detail or entry.label.capitalize(),
            entry.folder,
            label=label,
        )
    purpose = "App data"
    if entry.relative.is_relative_to(".config"):
        purpose = "App settings"
    elif entry.relative.is_relative_to(".local/state"):
        purpose = "App state, history or logs"
    elif entry.relative.is_relative_to(".local/share"):
        purpose = "App data or user content"
    return FileRow(name, purpose, entry.folder, selectable=True, label=label)


def file_rows(state: keep.Inventory, mode: str) -> list[FileRow]:
    entries = [e for e in state.entries if state.matches(e, mode)]
    apps = Counter(e.relative.name for e in entries if e.relative.parent in LOCATIONS)
    rows = []
    for entry in entries:
        path = entry.relative
        label = ""
        if path.parent in LOCATIONS and apps[path.name] > 1:
            label = f"{path.name} · {LOCATIONS[path.parent]}"
        rows.append(home_row(entry, label))
    return sorted(rows, key=lambda row: (not row.label, row.label.partition(" · ")[0].casefold()))


@dataclass
class Files:
    groups: dict[str, list[FileRow]] = field(default_factory=dict)
    phase: str = ""
    saved: set[str] = field(default_factory=set)
    changes: set[str] = field(default_factory=set)

    @property
    def editable(self) -> bool:
        return bool(self.groups) and self.phase in ("", "pending")

    @property
    def selected(self) -> set[str]:
        return self.saved ^ self.changes

    def reload(self) -> "Files":
        state = keep.inventory(stark.POLICY)
        fresh = Files({mode: file_rows(state, mode) for mode in FILTERS}, state.phase)
        if fresh.editable:
            fresh.saved = state.saved
            if state.saved == self.saved:
                fresh.changes = self.changes.intersection(
                    row.name for row in fresh.groups["clears"] if row.selectable
                )
        return fresh

    def status(self) -> str:
        if self.phase == "unverified":
            return "Check unverified paths in Pending."
        if self.phase == "restore":
            return "Press R to restore your backup."
        if not self.changes:
            return NEXT_BOOT if self.saved else ""
        notes = []
        if added := self.changes - self.saved:
            notes.append(f"{len(added)} to keep")
        if dropped := self.saved & self.changes:
            notes.append(f"{len(dropped)} to drop")
        return "   ".join(notes)


@dataclass
class History:
    rows: list[HistoryRow] = field(default_factory=list)
    base: int | None = None

    @classmethod
    def load(cls) -> "History":
        return cls([generation_row(row) for row in reversed(list(stark.generation_rows()))])


def generation_row(row: stark.Generation) -> HistoryRow:
    day = row.timestamp.split(" ")[0]
    today = date.today()
    when = {str(today): "Today", str(today - timedelta(days=1)): "Yesterday"}.get(day, day)
    labels = " · ".join(role.capitalize() for role in row.roles)
    info = row.timestamp
    if row.roles:
        info += " · Protected"
    elif row.protected:
        info += " · Protected (recent)"
    return HistoryRow(row.number, row.previous, info, when, labels)


def folder_tree(root: int) -> tuple[Text, str]:
    """Limit the whole tree, not each branch, and never follow directory links."""
    lines: list[Text] = []
    size = 0
    partial = False

    def visit(fd: int, prefix: str, depth: int) -> None:
        nonlocal size, partial
        with os.scandir(fd) as entries:
            children = sorted(
                islice(entries, TREE_LIMIT + 1 - len(lines)),
                key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.casefold()),
            )
        for i, entry in enumerate(children):
            if len(lines) > TREE_LIMIT:
                return
            last = i == len(children) - 1
            line = Text().append(prefix + ("└─ " if last else "├─ "), style="dim")
            lines.append(line)
            name = stark.display_path(entry.name)
            if not entry.is_dir(follow_symlinks=False):
                line.append(name + "@" if entry.is_symlink() else name, style="dim")
                try:
                    meta = os.stat(entry.name, dir_fd=fd, follow_symlinks=False)
                    if stat.S_ISREG(meta.st_mode):
                        size += meta.st_size
                except OSError:
                    partial = True
                continue
            line.append(name + "/", style="bold")
            if depth == TREE_DEPTH:
                partial = True
                line.append("…")
                continue
            try:
                child = os.open(entry.name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    visit(child, prefix + ("   " if last else "│  "), depth + 1)
                finally:
                    os.close(child)
            except OSError:
                partial = True
                line.append(" (unavailable)")

    visit(root, "", 1)
    if len(lines) > TREE_LIMIT:
        partial = True
        lines[TREE_LIMIT:] = [Text("…", style="dim")]
    return (Text("\n").join(lines) if lines else Text("Empty folder")), (
        "≥ " if partial else ""
    ) + decimal(size)


def contents(name: str, *, reveal: bool = False) -> tuple[str | Syntax | Text, str]:
    """Read a bounded preview without following links or waiting on a pipe."""
    flags = os.O_RDONLY | os.O_NOFOLLOW
    try:
        fd = os.open(Path.home(), flags | os.O_DIRECTORY)
        try:
            # A folder can turn into a file after inventory. Never open it on focus.
            flags |= os.O_NONBLOCK if reveal else os.O_DIRECTORY
            for part in Path(name).parts:
                child = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = child
            meta = os.fstat(fd)
            if stat.S_ISDIR(meta.st_mode):
                return folder_tree(fd)
            if not stat.S_ISREG(meta.st_mode):
                return "Special file · no preview", ""
            raw = os.read(fd, PREVIEW_BYTES + 1)
        finally:
            os.close(fd)
    except OSError as error:
        return f"Preview unavailable: {error.strerror}", ""
    size = decimal(meta.st_size)
    if b"\0" in raw:
        return "Binary file", size
    text = raw[:PREVIEW_BYTES].decode(errors="replace").expandtabs(4)
    text = "".join(c if c.isprintable() or c == "\n" else ascii(c)[1:-1] for c in text)
    if not text:
        return "Empty file", size
    if len(raw) > PREVIEW_BYTES:
        text += "\n…"
    return Syntax(text, Syntax.guess_lexer(name), word_wrap=True, theme="ansi_dark"), size


async def generation_info(previous: int, number: int) -> Text:
    try:
        diff = await stark.diff_output([previous, number], color=True)
        # The store paths in dix's header obscure the actual changes on small screens.
        changes = Text("\n").join(
            line
            for line in Text.from_ansi(diff).split("\n")
            if not line.plain.startswith(("<<< ", ">>> "))
        )
        return changes if changes.plain.strip() else Text("No changes.")
    except (OSError, ValueError) as error:
        return Text(f"Comparison unavailable: {error}")


def prune() -> str:
    """Prune may replace its process with sudo."""
    try:
        subprocess.run([sys.executable, "-I", stark.CLI, "prune"], check=True)
        return "Prune complete."
    except (KeyboardInterrupt, EOFError):
        return "Cancelled"
    except (subprocess.CalledProcessError, OSError) as error:
        return str(error)
    finally:
        with suppress(KeyboardInterrupt, EOFError):
            input("\nPress Enter to return to Stark ")


class HelpDialog(ModalScreen[None]):
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "close", "Back"),
        Binding("?", "close", show=False),
    ]

    def __init__(self, tab: int) -> None:
        super().__init__()
        self.tab = tab

    @override
    def compose(self) -> ComposeResult:
        shortcuts: dict[str, list[str]] = {}
        keys = Browser.FILE_KEYS if self.tab == 0 else Browser.HISTORY_KEYS
        for binding in Binding.make_bindings([*keys, *Browser.COMMON_KEYS]):
            if binding.description:
                key = binding.key_display or self.app.get_key_display(binding)
                shortcuts.setdefault(key, []).append(binding.description)
        content = Text()
        for key, actions in shortcuts.items():
            content.append(f"{key:<12}", style="bold")
            content.append(" / ".join(actions) + "\n")
        with Vertical(classes="dialog") as panel:
            panel.border_title = f"{TABS[self.tab]} · Shortcuts"
            with VerticalScroll():
                yield Static(content)
            yield Footer()

    def action_close(self) -> None:
        self.dismiss()


class KeepDialog(ModalScreen[bool]):
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "confirm", "Confirm", priority=True),
        ("escape", "cancel", "Back"),
    ]

    def __init__(self, paths: list[str], baseline: set[str] | None = None) -> None:
        super().__init__()
        self.paths = paths
        self.baseline = baseline
        self.decision = Event()
        self.phase = "checking"
        self.prompt = Static("Checking files…", markup=False)
        self.names = Static(markup=False)

    @override
    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog") as panel:
            panel.border_title = "Save changes" if self.baseline is not None else "Restore backup"
            with VerticalScroll():
                yield self.prompt
                yield self.names
            yield Footer()

    def on_mount(self) -> None:
        self.run_keep()

    def on_unmount(self) -> None:
        self.decision.set()

    def present(self, change: keep.Edit | keep.Restore) -> None:
        if isinstance(change, keep.Edit):
            self.prompt.update(
                ("Keep apps closed until restore.\n" if self.paths else "")
                + ("Dropped files stay until reboot.\n" if change.dropped else "")
            )
            paths = [f"+ Keep  {name}" for name in change.added] + [
                f"− Drop  {name}" for name in change.dropped
            ]
        else:
            self.prompt.update("Restore these files and folders from backup.\n")
            paths = change.paths
        self.names.update("\n".join(paths))
        self.phase = "review"
        self.refresh_bindings()

    def review(self, change: keep.Edit | keep.Restore) -> None:
        self.app.call_from_thread(self.present, change)
        self.decision.wait()
        if self.phase != "saving":
            raise ValueError("Cancelled.")

    @work(thread=True)
    def run_keep(self) -> None:
        try:
            keep.run(
                self.paths,
                False,
                stark.POLICY,
                False,
                review=self.review,
                baseline=self.baseline,
                checkout=stark.checked_checkout() if self.baseline is not None else None,
            )
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            self.app.call_from_thread(self.failed, keep.failure(error))
        else:
            self.app.call_from_thread(self.dismiss, True)

    def failed(self, message: str) -> None:
        if self.phase == "cancelled":
            self.dismiss(False)
            return
        self.prompt.update(message)
        self.names.update("")
        self.phase = "failed"
        self.refresh_bindings()

    @override
    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "confirm":
            return self.phase == "review"
        if action == "cancel":
            return self.phase in ("review", "failed")
        return True

    def action_confirm(self) -> None:
        self.phase = "saving"
        self.prompt.update(
            "Saving and verifying with Nix…" if self.baseline is not None else "Restoring…"
        )
        self.refresh_bindings()
        self.decision.set()

    def action_cancel(self) -> None:
        if self.phase == "review":
            self.phase = "cancelled"
            self.decision.set()
        else:
            self.dismiss(False)


class Browser(App[None]):
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    $outline: ansi_bright_black;
    Screen { padding: 0 1; }
    ModalScreen { padding: 0; align: center middle; }
    .dialog {
        width: 90%; max-width: 70; height: auto; max-height: 90%;
        background: $background; border: round $primary; padding: 1 2;
    }
    HelpDialog .dialog { max-width: 42; }
    .dialog VerticalScroll {
        height: auto; max-height: 100%; border: none; padding: 0;
    }
    .dialog VerticalScroll:focus-within { border: none; }
    #header { height: 1; margin-top: 1; }
    #brand { width: 9; padding-left: 1; text-style: bold; color: $primary; }
    #host { width: 1fr; text-align: right; padding-right: 1; }
    .compact #host, .compact #brand { display: none; }
    Tabs { height: 1; }
    #tabs { width: 34; }
    Tabs Underline { display: none; }
    Tabs Tab {
        height: 1; margin-right: 1; text-style: dim;
        background: $background; color: $foreground;
    }
    Tabs Tab.-active, Tabs:focus Tab.-active {
        text-style: bold; color: $primary; background: $background;
    }
    Tabs Tab:hover { text-style: bold; color: $foreground; }
    #bar { height: 3; align-horizontal: right; }
    #filters { width: 1fr; margin-top: 1; }
    #filters Tab { padding: 0 1; margin: 0; }
    #bar Input { width: 28%; }
    Input { width: 1fr; max-width: 42; height: 3; }
    Input > .input--placeholder { color: $foreground; text-style: dim; }
    Input:ansi > .input--cursor {
        color: $primary; background: $background; text-style: bold underline;
    }
    Input, OptionList, VerticalScroll {
        border: round $outline;
        border-title-color: $foreground;
        border-title-style: bold;
        padding: 0 1;
        background: $background;
        scrollbar-size-vertical: 1;
    }
    OptionList {
        width: 36%; min-width: 21; height: 1fr; margin-right: 1;
        text-wrap: nowrap; text-overflow: ellipsis;
    }
    OptionList > .option-list--option { padding: 0 1; }
    Input:focus, OptionList:focus, VerticalScroll:focus-within { border: round $primary; }
    OptionList > .option-list--option-highlighted,
    OptionList:focus > .option-list--option-highlighted {
        background: $primary; color: $ansi-background; text-style: bold;
    }
    VerticalScroll { scrollbar-gutter: stable; }
    #notice { height: auto; margin-bottom: 1; padding-right: 1; }
    #view-only { color: $primary; text-style: bold; }
    #info { text-style: dim; }
    Footer, FooterKey { background: $background; }
    FooterKey > .footer-key--key { color: $primary; background: $background; }
    #status { color: $foreground; height: auto; }
    #small, .small > * { display: none; }
    .small > #small { display: block; }
    """
    FILE_KEYS: ClassVar[list[BindingType]] = [
        Binding("space", "mark", "Keep", key_display="Space", priority=True),
        Binding("space", "drop", "Drop", key_display="Space", priority=True),
        Binding("enter", "open", "Save", key_display="Enter", priority=True),
        ("x", "reset", "Reset"),
        Binding("tab", "filter", "Filter", key_display="Tab", priority=True),
        ("R", "resume", "Restore"),
        ("escape", "discard", "Undo"),
    ]
    HISTORY_KEYS: ClassVar[list[BindingType]] = [
        ("c", "compare", "Compare"),
        Binding("enter", "expand", "Expand", key_display="Enter", priority=True),
        ("P", "prune", "Prune"),
    ]
    COMMON_KEYS: ClassVar[list[BindingType]] = [
        ("/", "search", "Search"),
        Binding("enter", "accept", "Done", key_display="Enter", priority=True),
        ("?", "shortcuts", "Help"),
        Binding("g", "jump(0)", "First", show=False),
        Binding("G", "jump(-1)", "Last", show=False),
        ("escape", "dismiss", "Back"),
        ("r", "reload", "Refresh"),
        ("q", "quit", "Quit"),
        Binding("right", "detail", "Expand", key_display="→", show=False),
        Binding("left", "dismiss", show=False),
        Binding("j", "move(1)", "Move", key_display="↑/↓ or k/j", show=False),
        Binding("k", "move(-1)", show=False),
        Binding("pageup", "page(-1)", "Scroll", key_display="PgUp/PgDn", show=False, priority=True),
        Binding("pagedown", "page(1)", show=False, priority=True),
        *(Binding(str(i + 1), f"switch({i})", name, show=False) for i, name in enumerate(TABS)),
    ]
    BINDINGS: ClassVar[list[BindingType]] = [*FILE_KEYS, *HISTORY_KEYS, *COMMON_KEYS]

    def __init__(self) -> None:
        super().__init__()
        self.theme = "ansi-dark"
        self.tab = 0
        self.mode = "clears"
        self.files = Files()
        self.history = History()
        self.rows: Sequence[Row] = []
        self.positions: dict[str, str] = {}
        self.detail: Row | None = None
        self.message = ""
        self.search = Input(placeholder="Search")
        self.listing = OptionList()
        self.preview = VerticalScroll()
        self.badge = Static("View only", id="view-only")
        self.info = Static(id="info", markup=False)
        self.body = Static(markup=False)
        self.status = Static(id="status", markup=False)

    @override
    def compose(self) -> ComposeResult:
        yield Static("Resize to 55×15 or larger · q Quit", id="small")
        with Horizontal(id="header"):
            yield Static("STARK", id="brand")
            yield Tabs(
                *(Tab(f"{i + 1} {name}", id=f"tab{i}") for i, name in enumerate(TABS)), id="tabs"
            )
            yield Static(f"Host: {os.uname().nodename.capitalize()}", id="host", markup=False)
        with Horizontal(id="bar"):
            yield Tabs(*(Tab(label, id=mode) for mode, label in FILTERS.items()), id="filters")
            yield self.search
        with Horizontal():
            yield self.listing
            with self.preview:
                with Vertical(id="notice"):
                    yield self.badge
                    yield self.info
                yield self.body
        yield self.status
        yield Footer()

    def on_mount(self) -> None:
        self.action_reload()

    def on_resize(self, event: events.Resize) -> None:
        screen = self.listing.screen
        screen.set_class(event.size.width < 55 or event.size.height < 15, "small")
        screen.set_class(event.size.width < 54 + len(os.uname().nodename), "compact")
        self.filter_labels()

    def filter_labels(self) -> None:
        for mode, label in FILTERS.items():
            if self.size.width < 79:
                label = {"clears": "Temp", "unverified": "Check", "generated": "Gen"}.get(
                    mode, label
                )
            if mode in self.files.groups:
                label += f" {len(self.files.groups[mode])}"
            self.query_one(f"#{mode}", Tab).label = label

    def action_switch(self, index: int) -> None:
        self.query_one("#tabs", Tabs).active = f"tab{index}"

    def on_tabs_tab_activated(self, event: Tabs.TabActivated) -> None:
        if event.tabs.id == "tabs":
            tab = int(event.tabs.active[-1])
            if self.tab != tab:
                self.tab = tab
                self.search.value = ""
                self.action_reload()
        elif event.tabs.active and self.mode != event.tabs.active:
            self.mode = event.tabs.active
            self.rows = []
            self.listing.clear_options()
            self.filter_rows()
            self.update_status()
            self.listing.focus()

    @work(exclusive=True, group="load")
    async def action_reload(self, message: str = "") -> None:
        self.detail = None
        self.history = History()
        previous = self.files
        if self.tab == 0:
            self.files = Files()
            self.filter_labels()
        self.rows = []
        self.listing.clear_options()
        self.workers.cancel_group(self, "preview")
        self.query_one("#filters").display = self.tab == 0
        self.layout_panels()
        self.show_preview("Preview", "Loading…")
        self.message = message
        try:
            if self.tab == 0:
                self.files = await asyncio.to_thread(previous.reload)
                self.filter_labels()
            else:
                self.history = await asyncio.to_thread(History.load)
        except (OSError, ValueError) as error:
            self.message = str(error)
        self.filter_rows()
        self.update_status()

    def layout_panels(self) -> None:
        split = not self.detail
        self.query_one("#bar").display = self.listing.display = split
        (self.listing if split else self.preview).focus()
        self.refresh_bindings()

    def update_status(self) -> None:
        note = self.message
        if self.tab == 0:
            note = note or self.files.status()
        elif self.history.base is not None:
            note = f"Comparing from #{self.history.base} · Esc to clear"
        self.status.update(note)
        self.refresh_bindings()

    def prompt(self, row: Row) -> Text:
        if isinstance(row, HistoryRow):
            return Text("  ".join(filter(None, (f"#{row.name}", row.label, row.tag))))
        markable = row.selectable and self.files.editable
        if markable:
            saved = row.name in self.files.saved
            if row.name in self.files.changes:
                prefix = "[-] " if saved else "[+] "
            else:
                prefix = "[x] " if saved else "[ ] "
        else:
            prefix = " —  " if self.mode == "clears" else ""
        suffix = "/" if row.folder else ""
        prompt = Text(prefix + stark.display_path(row.label or row.name) + suffix)
        if markable:
            prompt.apply_meta({"mark": True}, 0, 3)
        return prompt

    def on_input_changed(self) -> None:
        self.filter_rows()

    @property
    def view(self) -> str:
        return self.mode if self.tab == 0 else "history"

    def filter_rows(self) -> None:
        items = self.history.rows if self.tab else self.files.groups.get(self.mode, [])
        query = self.search.value.casefold()
        rows = [r for r in items if query in f"{r.name} {r.label}".casefold()] if query else items
        if rows != self.rows:
            self.rows = rows
            self.listing.clear_options().add_options(self.prompt(r) for r in rows)
            target = self.positions.get(self.view)
            self.listing.highlighted = next(
                (i for i, r in enumerate(rows) if r.name == target), 0 if rows else None
            )
        self.listing.border_title = f"{len(rows)}/{len(items)}" if query else ""
        if not self.rows:
            self.workers.cancel_group(self, "preview")
            empty = {
                "clears": "No temporary paths.",
                "persistent": "No kept paths.",
                "pending": "Nothing pending.",
                "unverified": "No paths need checking.",
                "generated": "No generated paths.",
                "history": "No system generations found.",
            }
            message = empty[self.view] if self.tab or self.files.groups else ""
            self.show_preview("Preview", "No matches · Esc to clear" if query else message)
        self.refresh_bindings()

    @property
    def current(self) -> Row | None:
        index = self.listing.highlighted
        return self.rows[index] if index is not None and index < len(self.rows) else None

    def on_option_list_option_highlighted(self) -> None:
        if row := self.current:
            self.positions[self.view] = row.name
            self.load_preview(row)
        self.refresh_bindings()

    def load_preview(self, row: Row) -> None:
        self.workers.cancel_group(self, "preview")
        if isinstance(row, FileRow):
            title = stark.display_path(row.name)
            if not row.folder and self.detail is not row:
                self.show_preview(title, "Press → or double-click to show file contents.", row)
                return
            self.show_preview(title, "Loading…", row)
            self.preview_file(row)
            return
        previous = self.history.base or row.previous
        title = f"#{previous} → #{row.number}" if previous else f"#{row.number}"
        if previous == row.number:
            self.show_preview(title, "Select another generation.", row)
        elif previous is None:
            self.show_preview(title, Text("No earlier generation."), row)
        else:
            self.show_preview(title, "Loading…", row)
            self.preview_diff(row, previous)

    @work(group="preview")
    async def preview_file(self, row: FileRow) -> None:
        await asyncio.sleep(0.035)
        content, size = await asyncio.to_thread(contents, row.name, reveal=not row.folder)
        self.body.update(content)
        self.preview.border_subtitle = size

    @work(group="preview")
    async def preview_diff(self, row: HistoryRow, previous: int) -> None:
        await asyncio.sleep(0.035)
        self.body.update(await generation_info(previous, row.number))

    def show_preview(
        self, title: str, content: str | Text | Syntax, row: Row | None = None
    ) -> None:
        self.preview.border_title = Text(title)
        self.preview.border_subtitle = ""
        self.preview.scroll_home(animate=False)
        self.show_notice(row)
        self.body.update(content)

    def show_notice(self, row: Row | None) -> None:
        info = row.info if row else ""
        badge = "View only"
        if row and self.view == "pending" and self.files.phase == "restore":
            info = "Mounted from /persist."
        elif isinstance(row, FileRow) and row.selectable and self.files.editable:
            badge = f"{row.info} · {'Folder' if row.folder else 'File'}"
            if row.name in self.files.saved:
                info = (
                    "Pending · Keep the app closed until restore."
                    if row.name in self.files.selected
                    else "Drop on save. Original stays until reboot."
                )
            elif row.name in self.files.selected:
                info = "Back up the entire folder." if row.folder else "Back up this file."
            else:
                info = "Cleared on reboot."
        self.query_one("#notice").display = bool(info)
        self.badge.display = self.tab == 0 and self.mode != "persistent"
        self.badge.update(badge)
        self.info.update(info)

    @override
    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if isinstance(self.screen, ModalScreen):
            return False
        if self.screen.has_class("small"):
            return action == "quit"
        if self.search.has_focus:
            return action in ("dismiss", "accept")
        row = self.current
        if action == "resume":
            return self.tab == 0 and self.files.phase == "restore"
        if self.detail:
            return action in (
                "accept",
                "dismiss",
                "move",
                "page",
                "switch",
                "reload",
                "quit",
                "shortcuts",
            )
        if action in ("mark", "drop"):
            if not isinstance(row, FileRow) or not row.selectable or not self.files.editable:
                return False
            return action == ("drop" if row.name in self.files.selected else "mark")
        if action in ("compare", "expand"):
            return isinstance(row, HistoryRow)
        if action in ("jump", "detail"):
            return row is not None
        editing = self.files.editable and self.view in ("clears", "pending")
        if action == "reset":
            return editing and bool(self.files.selected)
        if action in ("open", "discard"):
            return (
                editing and bool(self.files.changes) and (action == "open" or not self.search.value)
            )
        if action == "dismiss":
            return bool(self.search.value) or self.history.base is not None
        if action == "filter":
            return self.tab == 0
        if action == "prune":
            return self.tab == 1
        return action != "accept"

    def action_filter(self) -> None:
        modes = list(FILTERS)
        self.query_one("#filters", Tabs).active = modes[(modes.index(self.mode) + 1) % len(modes)]

    def action_shortcuts(self) -> None:
        self.push_screen(HelpDialog(self.tab))

    def action_jump(self, index: int) -> None:
        self.listing.highlighted = index % len(self.rows)

    def action_compare(self) -> None:
        if isinstance(row := self.current, HistoryRow):
            self.history.base = None if self.history.base == row.number else row.number
            self.load_preview(row)
            self.update_status()

    def action_search(self) -> None:
        self.search.focus()

    def action_move(self, direction: int) -> None:
        if not self.listing.display:
            self.preview.scroll_relative(y=direction)
        elif direction > 0:
            self.listing.action_cursor_down()
        else:
            self.listing.action_cursor_up()

    def action_page(self, direction: int) -> None:
        self.preview.scroll_relative(y=direction * self.preview.content_size.height)

    def action_dismiss(self) -> None:
        if self.detail:
            row, self.detail = self.detail, None
            if isinstance(row, FileRow) and not row.folder:
                self.load_preview(row)
        elif self.search.value or self.search.has_focus:
            self.search.value = ""
        elif self.history.base is not None:
            self.history.base = None
            if row := self.current:
                self.load_preview(row)
            self.update_status()
        self.layout_panels()

    def action_discard(self) -> None:
        self.set_changes(set())

    def action_reset(self) -> None:
        self.set_changes(self.files.saved.copy())

    def set_changes(self, changes: set[str]) -> None:
        changed = self.files.changes ^ changes
        self.files.changes = changes
        self.message = ""
        for index, row in enumerate(self.rows):
            if row.name in changed:
                self.listing.replace_option_prompt_at_index(index, self.prompt(row))
        self.show_notice(self.current)
        self.update_status()

    def action_expand(self) -> None:
        self.detail = self.current
        if isinstance(self.detail, FileRow) and not self.detail.folder:
            self.load_preview(self.detail)
        self.layout_panels()

    action_detail = action_expand

    def on_click(self, event: events.Click) -> None:
        if event.widget is not self.listing or not self.current or "option" not in event.style.meta:
            return
        if event.chain == 2:
            self.action_expand()
        elif event.style.meta.get("mark"):
            self.action_mark()

    def action_mark(self) -> None:
        row = self.current
        if isinstance(row, FileRow) and row.selectable and self.files.editable:
            self.set_changes(self.files.changes ^ {row.name})

    action_drop = action_mark

    def action_accept(self) -> None:
        if self.search.has_focus:
            self.listing.focus()
        else:
            self.action_dismiss()

    def action_open(self) -> None:
        self.push_screen(KeepDialog(sorted(self.files.selected), self.files.saved), self.kept)

    def action_resume(self) -> None:
        self.push_screen(KeepDialog([]), self.kept)

    def kept(self, saved: bool | None) -> None:
        if not saved:
            return
        if self.files.phase == "restore":
            message = "Restored."
        elif self.files.selected:
            message = NEXT_BOOT
        else:
            message = "Pending cleared. If already built, rerun stark boot."
        self.files = Files()
        self.action_reload(message)

    def action_prune(self) -> None:
        with self.suspend():
            message = prune()
        self.action_reload(message)
