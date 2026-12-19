"""Small, line-oriented live USB interface. Never persist subprocess output or input."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import termios
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path

started = time.monotonic()
verbose = False
current = "Startup"
events = deque(maxlen=128)
progress = ""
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
    "Deliver checkout": "Check available space and whether ~/Projects/stark already exists.",
}


def terminal():
    return sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def interactive():
    return terminal() and sys.stdin.isatty()


def style(text, code="2"):
    if terminal() and "NO_COLOR" not in os.environ:
        return f"\033[{code}m{text}\033[0m"
    return text


def elapsed():
    minutes, seconds = divmod(int(time.monotonic() - started), 60)
    return f"{minutes:02}:{seconds:02}"


def note(message):
    line = f"{elapsed()}  {message}"
    events.append(line)
    if verbose:
        print(style(line), file=sys.stderr)


def report(message):
    note(message)
    if not verbose:
        print(message, file=sys.stderr)


def heading(title):
    global current
    current = title
    events.append(f"{elapsed()}  {title}")
    print("\n" + style(title, "1;36"), flush=True)


def fields(**values):
    width = max(map(len, values))
    columns = shutil.get_terminal_size().columns
    for label, value in values.items():
        text = str(value).encode("ascii", "backslashreplace").decode()
        text = "".join(c if c.isprintable() else "?" for c in text)
        if len(text) + width + 4 > columns:
            print(f"  {style(label)}\n  {text}")
        else:
            print(f"  {style(label.ljust(width))}  {text}")


def done(title):
    unicode = terminal() and os.getenv("TERM") != "linux" and sys.stdout.encoding == "utf-8"
    print(f"  {style('✓' if unicode else 'OK', '32')}  {title}", flush=True)


def spin(stop, title):
    frame = 0
    while not stop.wait(0.15):
        if not termios.tcgetattr(sys.stdin)[3] & termios.ECHO:
            continue
        width = shutil.get_terminal_size().columns - 1
        glyph = "|/-\\"[frame % 4]
        text = f"  {glyph}  {elapsed()}  {title}{progress}"
        print("\r\033[K" + text[:width], end="", flush=True)
        frame += 1


@contextmanager
def stage(title, *, animate=True):
    global current
    current = title
    note(f"Start: {title}")
    stop = threading.Event()
    thread = None
    if animate and interactive() and not verbose:
        thread = threading.Thread(target=spin, args=(stop, title))
        thread.start()
    elif not verbose:
        print(f"  ..  {title}", flush=True)
    try:
        yield
    finally:
        if thread:
            stop.set()
            thread.join()
            print("\r\033[K", end="", flush=True)
    note(f"Done: {title}")
    if not verbose and interactive():
        done(title)


def cause(data):
    if isinstance(data, bytes):
        data = data.decode(errors="replace")
    if data in CAUSES.values():
        return data
    text = data.lower()
    return next((message for key, message in CAUSES.items() if key in text), "")


def nix_progress(line, activities):
    global progress
    try:
        event = json.loads(line[5:])
    except ValueError:
        return
    # Nix actCopyPaths / actBuilds and resProgress. Ignore unknown schemas.
    if not isinstance(event, dict) or not isinstance(event.get("id"), int):
        return
    key = event["id"]
    if event.get("action") == "start":
        if event.get("type") in (103, 104):
            activities[key] = "copies" if event["type"] == 103 else "builds"
    elif event.get("action") == "result" and event.get("type") == 105 and key in activities:
        match event.get("fields"):
            case [int(done), int(total), *_] if 0 <= done <= total and total:
                progress = f"  {activities[key]} {done}/{total}"


def diagnostics(stream, *, seeding=False):
    activities = {}
    hint = ""
    warnings = set()
    for line in iter(lambda: stream.readline(8192), b""):
        if seeding and line.startswith(b"@stark "):
            report(line[7:].decode(errors="replace").strip())
            continue
        if line.startswith(b"@nix "):
            nix_progress(line, activities)
        if b"warning:" in line.lower():
            if message := cause(line):
                warnings.add(message)
        elif not hint:
            hint = cause(line)
    for message in sorted(warnings):
        report(f"Warning: {message}")
    if progress:
        note(progress.strip())
    return hint


def operation(args):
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


def run(*args):
    global progress
    # Disko reads the secret from stdin and writes both prompts to stdout without a newline.
    name = operation(args)
    stdout = None if name in ("Disko", "seed.py") else subprocess.DEVNULL
    progress = ""
    start = time.monotonic()
    with subprocess.Popen(args, stdout=stdout, stderr=subprocess.PIPE) as child:
        assert child.stderr is not None
        hint = diagnostics(child.stderr, seeding=name == "seed.py")
    progress = ""
    note(f"{name} exited {child.returncode} after {time.monotonic() - start:.1f}s")
    if child.returncode:
        raise subprocess.CalledProcessError(child.returncode, args, stderr=hint)


def explain(error):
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


def failure(error):
    print(style(f"\nFailed: {current}  {elapsed()}", "1;31"), file=sys.stderr)
    note(f"Failed: {current} ({type(error).__name__})")
    report(explain(error))
    try:
        print(f"Diagnostics: {save_log()}", file=sys.stderr)
    except OSError:
        print("Could not save diagnostics.", file=sys.stderr)
    while interactive() and input("[l]og, Enter to exit: ").strip().lower() == "l":
        print(*events, sep="\n")
