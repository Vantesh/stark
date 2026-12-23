"""Keyboard browser for the running system. All writes go through CLI review."""

import curses
import os
import stat
import subprocess
import sys
import textwrap
import time
import unicodedata
from contextlib import chdir, suppress
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from . import data, keep, stark

TABS = ("Persistence", "System", "Generations")
FILTERS = {"clears": "Clears on reboot", "persistent": "Persists"}


@dataclass(frozen=True)
class Row:
    name: str
    info: str = ""
    action: str = ""
    tag: str = ""
    previous: int | None = None


def home_row(entry: data.Entry) -> Row:
    eligible = entry.outcome == "clears" and not entry.blocked
    return Row(
        str(entry.relative),
        "\n\n".join(filter(None, [entry.detail, entry.blocked])),
        "keep" if eligible else "",
    )


def path_info(name: str) -> str:
    try:
        meta = (Path.home() / name).lstat()
    except OSError as error:
        return f"Metadata unavailable: {error.strerror}"
    kind = "Directory" if stat.S_ISDIR(meta.st_mode) else "File"
    if stat.S_ISLNK(meta.st_mode):
        kind = "Symbolic link"
    elif stat.S_ISREG(meta.st_mode):
        kind = f"File · {meta.st_size:,} bytes"
    modified = time.strftime("%Y-%m-%d %H:%M", time.localtime(meta.st_mtime))
    return f"{kind} · {stat.filemode(meta.st_mode)}\nModified  {modified}"


def folder_tree(root: int, width: int) -> str:
    """Limit the whole tree, not each branch, and never follow directory links."""
    lines: list[str] = []

    def visit(fd: int, prefix: str, depth: int) -> None:
        with os.scandir(fd) as entries:
            children = sorted(islice(entries, 101 - len(lines)), key=lambda e: e.name)
        for i, entry in enumerate(children):
            if len(lines) > 100:
                return
            last = i == len(children) - 1
            branch = prefix + ("└─ " if last else "├─ ")
            name = stark.display_path(entry.name)
            directory = entry.is_dir(follow_symlinks=False)
            room = width - len(branch) - (2 if directory else 0)
            if len(name) > room:
                tail = min(14, room // 2)
                name = name[: room - tail - 1] + "…" + name[-tail:]
            if not directory:
                lines.append(branch + name)
                continue
            lines.append(branch + name + "/")
            if depth == 8 or room < 11:
                lines[-1] += "…"
                continue
            try:
                child = os.open(entry.name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    visit(child, prefix + ("   " if last else "│  "), depth + 1)
                finally:
                    os.close(child)
            except OSError:
                lines.append(prefix + "   (unavailable)")

    visit(root, "", 1)
    if len(lines) > 100:
        lines[100:] = ["…"]
    return "\n".join(lines) or "Empty folder"


def contents(name: str, width: int = 80) -> str:
    """Read a bounded preview without following links or waiting on a pipe."""
    flags = os.O_RDONLY | os.O_NOFOLLOW
    try:
        fd = os.open(Path.home(), flags | os.O_DIRECTORY)
        try:
            for part in Path(name).parts:
                child = os.open(part, flags | os.O_NONBLOCK, dir_fd=fd)
                os.close(fd)
                fd = child
            meta = os.fstat(fd)
            if stat.S_ISDIR(meta.st_mode):
                return folder_tree(fd, width)
            if not stat.S_ISREG(meta.st_mode):
                return "Special file · no preview"
            raw = os.read(fd, 4097)
        finally:
            os.close(fd)
    except OSError as error:
        return f"Preview unavailable: {error.strerror}"
    if b"\0" in raw:
        return f"Binary file · {meta.st_size:,} bytes"
    text = raw[:4096].decode(errors="replace").expandtabs(4)
    return (text or "Empty file") + ("\n…" if len(raw) > 4096 else "")


def system_info(path: Path) -> dict[str, str]:
    fields = {}
    version = path / "nixos-version"
    if version.is_file():
        fields["NixOS"] = version.read_text().strip()
    modules = path / "kernel-modules/lib/modules"
    if modules.is_dir():
        fields["Kernel"] = ", ".join(sorted(p.name for p in modules.iterdir()))
    fields["Revision"] = stark.deployed_source(path)
    if (path / "src").is_dir():
        fields["Source"] = str((path / "src").resolve())
    return fields


def generation_info(previous: int, number: int) -> str:
    try:
        diff = stark.diff_output([previous, number])
        # The store paths in dix's header obscure the actual changes on small screens.
        changes = "\n".join(
            " ".join(line.split())
            for line in diff.splitlines()
            if not line.startswith(("<<< ", ">>> "))
        )
        return changes.strip() or "No changes."
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return f"Comparison unavailable: {error}"


def system_summary() -> dict[str, dict[str, str]]:
    generations, profile = stark.system_generations()
    roles = stark.generation_roles(generations, profile)
    sections = {"Health": stark.health()}
    builds: dict[tuple[Path, tuple[str, ...]], list[str]] = {}
    for role, path in stark.system_paths():
        numbers = tuple(f"#{n}" for n, tags in roles.items() if role in tags)
        builds.setdefault((path.resolve(), numbers), []).append(role)
    for (path, numbers), labels in builds.items():
        title = " · ".join(labels).title() + "   " + (", ".join(numbers) or "Unlisted")
        sections[title] = system_info(path)
    return sections


def terminal(argv: list[str]) -> str:
    """Give native prompts the terminal, then always restore curses."""
    curses.def_prog_mode()
    curses.endwin()
    try:
        print("$ stark", *argv, flush=True)
        with chdir(Path.cwd()):
            if argv[0] == "prune":
                # Prune may replace its process with sudo.
                subprocess.run([sys.executable, "-I", stark.CLI, *argv], check=True)
            else:
                stark.dispatch(argv)
        return "Finished · " + argv[0]
    except (KeyboardInterrupt, EOFError):
        return "Cancelled"
    except (SystemExit, subprocess.CalledProcessError, ValueError, OSError) as error:
        print(error)
        return str(error)
    finally:
        try:
            with suppress(KeyboardInterrupt, EOFError):
                input("\nPress Enter to return to Stark ")
        finally:
            curses.reset_prog_mode()


class Browser:
    def __init__(self) -> None:
        self.tab = 0
        self.cursor = 0
        self.mode = "clears"
        self.query = ""
        self.searching = False
        self.detail = False
        self.selected: set[str] = set()
        self.pending = False
        self.load()

    def load(self) -> None:
        self.items: list[Row] = []
        self.entries: list[data.Entry] = []
        self.previews: dict[int, str] = {}
        self.summary: dict[str, dict[str, str]] = {}
        self.message = ""
        self.unverified = 0
        try:
            if self.tab == 0:
                self.entries = data.inventory(stark.POLICY)
                self.unverified = sum(
                    e.outcome == "notice" and e.label != "generated" for e in self.entries
                )
                self.pending = keep.pending().is_dir()
                self.selected.intersection_update(
                    str(e.relative) for e in self.entries if home_row(e).action
                )
            elif self.tab == 1:
                self.summary = system_summary()
            else:
                for number, date, _, previous in stark.generation_rows():
                    self.items.append(Row(str(number), tag=date, previous=previous))
                self.items.reverse()
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            self.message = str(error)
        self.refresh()

    def refresh(self) -> None:
        self.offset = 0
        if self.tab == 0:
            self.items = [home_row(e) for e in self.entries if e.outcome == self.mode]
        self.rows = [r for r in self.items if self.query.casefold() in r.name.casefold()]
        if not self.rows:
            self.detail = False
        self.cursor = min(max(0, self.cursor), max(0, len(self.rows) - 1))

        if self.tab == 2 and self.rows:
            row = self.rows[self.cursor]
            number = int(row.name)
            if number not in self.previews:
                self.previews[number] = (
                    generation_info(row.previous, number)
                    if row.previous
                    else "Oldest generation; nothing to compare."
                )

    def run(self, args: list[str]) -> None:
        message = terminal(args)
        self.detail = False
        if message.startswith("Finished") and self.tab == 0:
            self.selected.clear()
        self.load()
        self.message = self.message or message

    def search(self, key: str) -> None:
        if key in ("\x1b", "\n", "KEY_ENTER"):
            self.searching = False
            if key == "\x1b":
                self.query = ""
        elif key in ("\b", "\x7f", "KEY_BACKSPACE"):
            self.query = self.query[:-1]
        elif len(key) == 1 and key.isprintable():
            self.query += key
        self.cursor = 0
        self.refresh()

    def key(self, key: str, page_size: int = 1) -> bool:
        if self.searching:
            self.search(key)
        elif key in ("q", "\x03"):
            return False
        elif key in ("KEY_PPAGE", "KEY_NPAGE"):
            self.offset += -page_size if key == "KEY_PPAGE" else page_size
        elif (self.detail or self.tab == 1) and key in ("KEY_UP", "k", "KEY_DOWN", "j"):
            self.offset += -1 if key in ("KEY_UP", "k") else 1
        elif key == "\x1b":
            if self.detail:
                self.detail = False
            elif self.query:
                self.query = ""
            elif self.tab == 0:
                self.selected.clear()
            self.refresh()
        elif key in ("1", "2", "3"):
            self.tab = int(key) - 1
            self.cursor = 0
            self.detail = False
            self.query = ""
            self.load()
        elif key == "/" and self.tab != 1:
            self.searching = True
            self.detail = False
        elif key == "r":
            self.load()
        elif key == "\t" and self.tab == 0:
            self.mode = "persistent" if self.mode == "clears" else "clears"
            self.cursor = 0
            self.refresh()
        else:
            self.action(key)
        return True

    def action(self, key: str) -> None:
        if self.tab == 0 and key == "R" and self.pending:
            self.run(["keep", "--resume"])
        elif self.tab == 2 and not self.detail and key == "P":
            self.run(["prune"])
        elif self.rows:
            row = self.rows[self.cursor]
            if key in ("KEY_UP", "k", "KEY_DOWN", "j"):
                self.detail = False
                self.cursor += -1 if key in ("KEY_UP", "k") else 1
                self.refresh()
            elif key == " " and row.action == "keep":
                self.selected.symmetric_difference_update({row.name})
            elif key in ("\n", "KEY_ENTER") and row.action == "keep":
                self.run(["keep", "--", *sorted(self.selected or {row.name})])
            elif self.tab == 2 and key in ("\n", "KEY_ENTER"):
                self.detail = not self.detail
                self.offset = 0
            elif self.tab == 2 and key in ("KEY_RIGHT", "KEY_LEFT"):
                self.detail = key == "KEY_RIGHT"
                self.offset = 0

    def hints(self, scrollable: bool) -> list[str]:
        if self.searching:
            return ["Enter Results", "Esc Clear search"]
        if self.detail:
            return ["↑↓ Scroll", "Esc Back", "q Quit"]
        if self.tab == 1:
            return (["↑↓ Scroll", "PgUp/PgDn Page"] if scrollable else []) + ["r Refresh", "q Quit"]
        hints = ["↑↓ Move"] if len(self.rows) > 1 else []
        if self.tab == 0:
            hints.append("Tab Filter")
            if self.rows and self.rows[self.cursor].action == "keep":
                hints.extend(["Space Select", "Enter Review"])
        elif self.tab == 2 and self.rows:
            hints.extend(["Enter Expand", "P Prune"])
        if scrollable:
            hints.append("PgUp/PgDn Scroll")
        return [*hints, "r Refresh", "q Quit"]


class Screen:
    def __init__(self, win: curses.window) -> None:
        self.win = win
        self.accent = curses.A_BOLD
        self.focus = curses.A_REVERSE
        self.edge = 0
        self.ok = self.warn = self.error = curses.A_BOLD
        if curses.has_colors() and not os.getenv("NO_COLOR"):
            with suppress(curses.error):
                curses.use_default_colors()
                curses.init_pair(1, curses.COLOR_CYAN, -1)
                curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)
                curses.init_pair(3, curses.COLOR_GREEN, -1)
                curses.init_pair(4, curses.COLOR_YELLOW, -1)
                curses.init_pair(5, curses.COLOR_RED, -1)
                self.ok = curses.color_pair(3)
                self.warn = curses.color_pair(4)
                self.error = curses.color_pair(5) | curses.A_BOLD
                self.edge = curses.color_pair(1)
                self.accent |= curses.color_pair(1)
                self.focus = curses.color_pair(2) | curses.A_BOLD

    def put(self, y: int, x: int, text: str, style: int = 0, limit: int | None = None) -> None:
        width = min(self.width - x - 1, limit if limit is not None else self.width)
        if width > 0 and 0 <= y < self.height:
            clean = stark.display_path(text)
            if not clean.isascii():
                cells = 0
                for i, char in enumerate(clean):
                    cells += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
                    if cells > width:
                        clean = clean[: max(0, i - 1)] + "…"
                        break
            elif len(clean) > width:
                clean = clean[: width - 1] + "…"
            with suppress(curses.error):
                self.win.addstr(y, x, clean, style)

    def box(self, top: int, left: int, bottom: int, width: int, title: str = "") -> None:
        rule = "─" * (width - 2)
        self.put(top, left, "╭" + rule + "╮", curses.A_DIM)
        if title:
            self.put(top, left + 2, f" {title} ", self.accent, width - 4)
        for y in range(top + 1, bottom):
            self.put(y, left, "│", curses.A_DIM)
            self.put(y, left + width - 1, "│", curses.A_DIM)
        self.put(bottom, left, "╰" + rule + "╯", curses.A_DIM)

    def header(self, b: Browser) -> None:
        self.put(0, 2, "STARK", self.accent)
        hostname = os.uname().nodename
        host_x = max(10, self.width - len(hostname) - 12)
        self.put(0, host_x, "Hostname:")
        self.put(0, host_x + 10, hostname, self.accent)
        y = 2 if self.height >= 20 else 1
        x = 2
        for i, title in enumerate(TABS):
            label = f" {i + 1} {title} "
            self.put(y, x, label, self.focus if b.tab == i else 0)
            x += len(label) + 1
        y += 1
        self.top = y + int(self.height >= 24)
        if b.tab == 1 or b.detail:
            return
        if b.tab == 0:
            x = 2
            for mode, label in FILTERS.items():
                count = sum(e.outcome == mode for e in b.entries)
                title = f" {label}  {count} "
                self.put(y, x, title, self.accent if b.mode == mode else curses.A_DIM)
                x += len(title) + 1
            self.top += 1
        else:
            y -= 1
        if b.query or b.searching:
            if self.width - x < len(b.query) + 6:
                y += 1
                x = 2
                self.top += 1
            query_width = self.width - x - 4
            cursor = "▏" if b.searching else ""
            self.put(y, x, f"/ {b.query[-query_width:]}{cursor}", self.accent)
        else:
            self.put(y, self.width - 10, "/ Search", curses.A_DIM)

    def listing(self, b: Browser, width: int, bottom: int) -> None:
        self.box(self.top, 1, bottom, width, "Paths" if b.tab == 0 else "History")
        if not b.rows:
            self.put(self.top + 1, 3, "No matching entries", curses.A_DIM, width - 4)
        size = self.page_size
        start = max(0, min(b.cursor - size // 2, len(b.rows) - size))
        for i, row in enumerate(b.rows[start : start + size]):
            active = start + i == b.cursor
            prefix = "› " if active and not self.edge else "  "
            if row.action == "keep":
                prefix += "[x] " if row.name in b.selected else "[ ] "
            name = stark.display_path(row.name)
            if b.tab == 2:
                name = f"#{name}"
                space = width - 5 - len(prefix) - len(name)
                date = row.tag if len(row.tag) <= space else row.tag[:10]
                if len(date) <= space:
                    name += " " + date.rjust(space)
            y = self.top + 1 + i
            if active and self.edge:
                self.put(y, 2, "▐", self.edge)
                self.put(y, width - 1, "▌", self.edge)
            self.put(y, 3, (prefix + name).ljust(width - 4), self.focus if active else 0, width - 4)

    def system(self, b: Browser, bottom: int) -> bool:
        lines: list[tuple[str, str, int]] = []
        for section, fields in b.summary.items():
            if lines:
                lines.append(("", "", 0))
            lines.append((section, "", self.accent))
            indent = max(map(len, fields), default=0) + 3
            for label, value in fields.items():
                style = 0
                if section == "Health":
                    if value in ("none", "no"):
                        style = self.ok
                    elif label.startswith("Failed") and value != "unavailable":
                        style = self.error
                    else:
                        style = self.warn
                parts = textwrap.wrap(value, self.width - indent - 8, break_on_hyphens=False)
                for i, part in enumerate(parts):
                    heading = label if i == 0 else ""
                    lines.append((heading.ljust(indent), part, style))
        b.offset = max(0, min(b.offset, len(lines) - self.page_size))
        self.box(self.top, 1, bottom, self.width - 2)
        for y, (key, value, style) in enumerate(
            lines[b.offset : b.offset + self.page_size], self.top + 1
        ):
            self.put(y, 3, key, curses.A_DIM if value else style, self.width - 6)
            if value:
                self.put(y, 3 + len(key), value, style)
        return len(lines) > self.page_size

    def details(self, b: Browser, left: int, width: int, bottom: int) -> bool:
        row = b.rows[b.cursor]
        if b.tab == 2:
            title = f"#{row.previous} → #{row.name}" if row.previous else f"#{row.name}"
            info = b.previews[int(row.name)]
        else:
            title = stark.display_path(row.name)
            preview = contents(row.name, width - 4) if b.mode == "clears" else path_info(row.name)
            info = "\n\n".join(filter(None, [row.info, preview]))
        lines = [
            part
            for line in info.splitlines()
            for part in textwrap.wrap(line, width - 4, break_on_hyphens=False) or [""]
        ]
        size = self.page_size
        b.offset = max(0, min(b.offset, len(lines) - size))
        self.box(self.top, left, bottom, width, title)
        for i, line in enumerate(lines[b.offset : b.offset + size]):
            self.put(self.top + 1 + i, left + 2, line, limit=width - 4)
        return len(lines) > size

    def footer(self, hints: list[str]) -> None:
        width = self.width - 4
        rows = [hints]
        if len("  ".join(hints)) > width:
            middle = (len(hints) + 1) // 2
            rows = [hints[:middle], hints[middle:]]
        for y, row in enumerate(rows, self.height - len(rows)):
            gap = width - sum(map(len, row))
            x = 2
            for i, hint in enumerate(row):
                key, label = hint.split(" ", 1)
                pos = x + gap * i // max(1, len(row) - 1)
                self.put(y, pos, key, self.accent)
                self.put(y, pos + len(key) + 1, label)
                x += len(hint)

    def draw(self, b: Browser) -> None:
        self.win.erase()
        self.height, self.width = self.win.getmaxyx()
        if self.height < 15 or self.width < 55:
            self.put(0, 0, "Resize to 55×15 or larger · q Quit")
            self.win.refresh()
            return
        self.header(b)
        status = b.message
        if b.tab == 0 and b.pending:
            status = "R Resume pending backup   " + status
        elif b.tab == 0 and b.selected:
            status = f"{len(b.selected)} selected · " + (status or "Esc clears selection")
        wraps = len("  ".join(b.hints(True))) > self.width - 4
        bottom = self.height - 2 - int(wraps) - int(bool(status)) - int(bool(b.unverified))
        self.page_size = bottom - self.top - 1
        if b.tab == 1:
            scrollable = self.system(b, bottom)
        else:
            left = 1
            if not b.detail:
                width = self.width * 2 // 5 if b.rows else self.width - 2
                self.listing(b, width, bottom)
                left = width + 2
            scrollable = bool(b.rows) and self.details(b, left, self.width - left - 1, bottom)
        self.put(bottom + 1, 2, status, self.accent)
        if b.unverified:
            self.put(
                bottom + 1 + bool(status),
                2,
                f"Unverified: {b.unverified} · Run stark inspect",
                self.warn,
            )
        self.footer(b.hints(scrollable))
        self.win.refresh()


def launch_tui() -> None:
    def run(win: curses.window) -> None:
        with suppress(curses.error):
            curses.curs_set(0)
        screen, browser = Screen(win), Browser()
        while True:
            screen.draw(browser)
            event = win.get_wch()
            key = curses.keyname(event).decode() if isinstance(event, int) else event
            if screen.width < 55 or screen.height < 15:
                if key == "q":
                    return
                continue
            if not browser.key(key, screen.page_size):
                return

    curses.wrapper(run)
