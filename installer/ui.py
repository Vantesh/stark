"""Progress and command output for the live USB. Never persist logs or input."""

import subprocess
import sys
import time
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


def fields(**values: object):
    width = max(map(len, values))
    for label, value in values.items():
        print(f"  {label:<{width}}  {ascii(str(value))[1:-1]}")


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
    if not screen:
        subprocess.run(args, input=stdin, text=True, check=True)
        return
    # Never show output from commands handling a passphrase or login hash.
    if stdin is not None:
        subprocess.run(args, input=stdin, text=True, check=True, capture_output=True)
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


def explain(error: Exception):
    if isinstance(error, subprocess.CalledProcessError):
        return f"{operation(error.cmd)} failed (exit {error.returncode})"
    if isinstance(error, OSError):
        return error.strerror or "System operation failed."
    if type(error) is ValueError:
        return str(error)
    return "Unexpected installer error. Check the live USB and configuration."


def failure(error: Exception):
    note(f"Failed: {current}: {explain(error)}")
