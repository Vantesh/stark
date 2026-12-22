"""Small, line-oriented live USB interface. Never persist subprocess output or input."""

import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path

started = time.monotonic()
current = "Startup"


def elapsed():
    minutes, seconds = divmod(int(time.monotonic() - started), 60)
    return f"{minutes:02}:{seconds:02}"


def note(message: str):
    print(f"{elapsed()}  {message}", file=sys.stderr, flush=True)


def heading(title: str):
    global current
    current = title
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
    subprocess.run(args, input=stdin, text=True, check=True)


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
