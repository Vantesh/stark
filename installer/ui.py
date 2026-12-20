"""Small, line-oriented live USB interface. Never persist subprocess output or input."""

import subprocess
import sys
import tempfile
import time
from collections import deque
from collections.abc import Sequence
from pathlib import Path
from typing import IO

from installer.hosts import CHECKOUT

started = time.monotonic()
verbose = False
current = "Startup"
events = deque(maxlen=128)
CAUSES = {
    "no space left": "Out of space. Check free space on the live and target filesystems.",
    "could not resolve": "Check the network connection and DNS.",
    "temporary failure in name resolution": "Check the network connection and DNS.",
    "unable to download": "Download failed. Check connectivity and cache availability.",
    "timed out": "Connection timed out. Check the network.",
    "permission denied": "Permission denied. Check access and sudo authentication.",
    "no valid signature": "Cache signature rejected. Check trusted keys.",
    "read-only file system": "A required filesystem is read-only.",
    "input/output error": "Storage I/O error. Check the drive before continuing.",
    "unknown parameter": "Unsupported mount option. Check the live USB kernel version.",
    "out of memory": "Out of memory. Check active swap.",
    "failed to build": "A package failed to build. Check the host configuration and dependencies.",
    "failed with exit code": "A build step failed. Check the package and host configuration.",
    "assertion failed": "Configuration assertion failed. Check the host settings.",
    "does not exist": "A required file or configuration option is missing.",
}
HINTS = {
    "Evaluate host configuration": "Check the host files on main and network access.",
    "Prepare Disko tools": "Check the network and free space in the live system.",
    "Encrypt and mount": "Check the passphrase confirmation and drive availability.",
    "Build and install on the SSD": "Check the network, target free space and EFI boot setup.",
    "Accounts and persistence": "Check the account names and password prompts.",
    "Deliver checkout": f"Check available space and whether ~/{CHECKOUT} already exists.",
}


def elapsed():
    minutes, seconds = divmod(int(time.monotonic() - started), 60)
    return f"{minutes:02}:{seconds:02}"


def note(message: str):
    line = f"{elapsed()}  {message}"
    events.append(line)
    if verbose:
        print(line, file=sys.stderr)


def report(message: str):
    note(message)
    if not verbose:
        print(message, file=sys.stderr)


def heading(title: str):
    global current
    current = title
    events.append(f"{elapsed()}  {title}")
    print(f"\n{title}", flush=True)


def fields(**values: object):
    width = max(map(len, values))
    for label, value in values.items():
        print(f"  {label:<{width}}  {ascii(str(value))[1:-1]}")


def cause(data: str | bytes):
    if isinstance(data, bytes):
        data = data.decode(errors="replace")
    if data in CAUSES.values():
        return data
    text = data.lower()
    return next((message for key, message in CAUSES.items() if key in text), "")


def diagnostics(stream: IO[bytes], *, seeding: bool = False):
    hint = ""
    warnings = set()
    for line in iter(lambda: stream.readline(8192), b""):
        if seeding and line.startswith(b"@stark "):
            report(line[7:].decode(errors="replace").strip())
            continue
        if b"warning:" in line.lower():
            if message := cause(line):
                warnings.add(message)
        elif not hint:
            hint = cause(line)
    for message in sorted(warnings):
        report(f"Warning: {message}")
    return hint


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


def run(*args: str | Path):
    # Disko reads the secret from stdin and writes both prompts to stdout without a newline.
    name = operation(args)
    stdout = None if name in ("Disko", "seed.py") else subprocess.DEVNULL
    start = time.monotonic()
    with subprocess.Popen(args, stdout=stdout, stderr=subprocess.PIPE) as child:
        assert child.stderr is not None
        hint = diagnostics(child.stderr, seeding=name == "seed.py")
    note(f"{name} exited {child.returncode} after {time.monotonic() - start:.1f}s")
    if child.returncode:
        raise subprocess.CalledProcessError(child.returncode, args, stderr=hint)


def explain(error: Exception):
    if isinstance(error, subprocess.CalledProcessError):
        name = operation(error.cmd)
        hint = cause(error.stderr or b"")
        return f"{name} (exit {error.returncode}): " + (
            hint or HINTS.get(current, "Check device access.")
        )
    if isinstance(error, OSError):
        return error.strerror or "System operation failed."
    if type(error) is ValueError:
        return str(error)
    return "Unexpected installer error. Check the live USB and configuration."


def save_log():
    log_path = Path(tempfile.mkdtemp(prefix="stark-")) / "install.log"
    log_path.touch(mode=0o600)
    log_path.write_text("\n".join(events) + "\n")
    return log_path


def failure(error: Exception):
    print(f"\nFailed: {current}  {elapsed()}", file=sys.stderr)
    note(f"Failed: {current} ({type(error).__name__})")
    report(explain(error))
    try:
        print(f"Diagnostics: {save_log()}", file=sys.stderr)
    except OSError:
        print("Could not save diagnostics.", file=sys.stderr)
    if (
        sys.stdin.isatty()
        and sys.stdout.isatty()
        and input("[l]og, Enter to exit: ").lower() == "l"
    ):
        print(*events, sep="\n")
