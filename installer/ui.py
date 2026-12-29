"""Progress and command output for the live USB. Never persist logs or input."""

import getpass
import subprocess
import sys
import time
import warnings
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from installer.tui import Installer

screen: "Installer | None" = None

started = time.monotonic()
current = "Startup"


def elapsed():
    minutes, seconds = divmod(int(time.monotonic() - started), 60)
    return f"{minutes:02}:{seconds:02}"


def note(message: str):
    if screen:
        screen.report(message)
        return
    print(f"{elapsed()}  {message}", file=sys.stderr, flush=True)


def heading(title: str):
    global current
    current = title
    if screen:
        screen.report(title, stage=True)
        return
    print(f"\n{elapsed()}  {title}", flush=True)


def choice(title: str, details: str, choices: list[str]) -> int:
    if screen:
        return int(screen.ask(title, details, choices=choices))
    print(details)
    for number, option in enumerate(choices, 1):
        print(f"  {number}. {option}")
    return number_input(title, len(choices))


def number_input(title: str, count: int) -> int:
    answer = input(f"{title} (number, q to cancel): ")
    if answer.lower() == "q":
        raise ValueError("Installation cancelled.")
    if not answer.isascii() or not answer.isdecimal() or not 1 <= int(answer) <= count:
        raise ValueError(f"Invalid selection. Choose 1–{count}.")
    return int(answer) - 1


def secret(title: str, message: str, *, confirm: bool = False) -> str:
    if screen:
        return screen.ask(f"4. {title}", message, secret=True)
    print(f"{title}\n{message}", flush=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass("Confirm password: " if confirm else "Password: ")


def finish(title: str, details: str, status: int = 0):
    if screen:
        screen.call_from_thread(screen.finish, title, details, status)
    elif status:
        note(f"{title}: {details}")
    else:
        heading(title)
        print(details)


def operation(args: Sequence[str | Path]):
    if isinstance(args, str):
        return "Command"
    if "--yes-wipe-all-disks" in args:
        return "Disko"
    if any(str(arg).endswith("/seed.py") for arg in args):
        return "seed.py"
    for name in ("nix", "nixos-install"):
        if name in args:
            return name
    return Path(args[1] if args[0] == "sudo" else args[0]).name


def run(*args: str | Path, stdin: str | None = None):
    if stdin is not None:
        # Discard both streams even on failure. A child can echo secret input.
        subprocess.run(
            args,
            input=stdin,
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return
    if not screen:
        subprocess.run(args, check=True)
        return
    with subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    ) as process:
        assert process.stdout
        for line in process.stdout:
            screen.report(line.rstrip())
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, args)


def explain(error: BaseException):
    if isinstance(error, subprocess.CalledProcessError):
        return f"{operation(error.cmd)} failed (exit {error.returncode})"
    if isinstance(error, OSError):
        return error.strerror or "System operation failed."
    if type(error) is ValueError:
        return str(error)
    return "Unexpected installer error. Check the live USB and configuration."
