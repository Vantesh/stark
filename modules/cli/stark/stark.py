"""Manage NixOS builds, generations and persistent files."""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from pathlib import Path

from . import keep, storage

CLI = Path(__file__).parents[1]
POLICY = Path("/etc/stark")
PROFILE = Path("/nix/var/nix/profiles/system")
BOOTED = Path("/run/booted-system")
ACTIVE = Path("/run/current-system")
SUDO = "/run/wrappers/bin/sudo"
EFIVARS = Path("/sys/firmware/efi/efivars")
MIN_GENERATIONS = 5


def log(message: str) -> None:
    print(f"stark: {message}", file=sys.stderr)


def checkout_path() -> Path:
    checkout = os.environ.get("NH_OS_FLAKE")
    if not checkout:
        raise ValueError("Set NH_OS_FLAKE to the Stark checkout.")
    return Path(checkout).resolve()


def checked_checkout() -> Path:
    checkout = checkout_path()
    metadata = checkout / ".git"
    invalid = f"Expected a Git checkout at {checkout}."
    if metadata.is_symlink() or not metadata.is_dir():
        raise ValueError(invalid)
    os.environ.pop("TACK_DIR", None)
    for name in subprocess.check_output(
        ["git", "rev-parse", "--local-env-vars"], text=True, cwd=checkout
    ).split():
        os.environ.pop(name, None)
    try:
        root, git_dir = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel", "--absolute-git-dir"], text=True, cwd=checkout
        ).splitlines()
    except (subprocess.CalledProcessError, ValueError, OSError):
        raise ValueError(invalid) from None
    if root != str(checkout) or Path(git_dir) != metadata:
        raise ValueError(invalid)
    return checkout


def pins_changed() -> bool:
    return bool(
        subprocess.check_output(["git", "status", "--porcelain", "-unormal", "--", ".tack/"])
    )


def pins_file(checkout: Path) -> Path:
    path = checkout / ".tack/pins.toml"
    if not path.is_file():
        raise ValueError(f"Missing {path}.")
    return path


def list_pins() -> None:
    groups = tomllib.loads(pins_file(checkout_path()).read_text())["inputs"]
    for group, pins in groups.items():
        print(group, *sorted(pins), sep="\n")


def checkout_lock(checkout: Path):
    if (POLICY / "home-state.json").is_file():
        keep.check_location(storage.read_policy(POLICY))
        return keep.transaction()
    # Standalone Stark can build a checkout before storage has been installed.
    return storage.locked(checkout)


def update_pins(names: list[str], exclude: list[str]) -> None:
    if any(name.startswith("-") for name in names + exclude):
        raise ValueError("Pin and group names cannot start with '-'.")
    checkout = checked_checkout()
    with checkout_lock(checkout) as lock:
        os.chdir(checkout)
        update_and_check(names, exclude, lock)


def update_and_check(names: list[str], exclude: list[str], lock: int) -> None:
    pins_file(Path.cwd())
    if pins_changed():
        raise ValueError("Commit or stash changes in .tack/ before updating.")
    log("Updating Tack pins...")
    flags = [f"--exclude={name}" for name in exclude]
    tack = "nixpkgs.legacyPackages.x86_64-linux.tack"
    subprocess.run(
        ["nix", "shell", "-f", "./.tack", tack, "-c", "tack", "update", *flags, *names],
        check=True,
        pass_fds=(lock,),
    )
    changes = subprocess.check_output(
        ["git", "status", "--short", "-uno", "--", ".", ":(exclude).tack"], text=True
    )
    if changes:
        log(f"Checking with these local changes:\n{changes.rstrip()}")
    elif not pins_changed() and checkout_deployed():
        log("Pins unchanged and checkout already deployed.")
        return
    subprocess.run(["git", "--no-pager", "diff", "HEAD", "--", ".tack/"], check=True)
    log("Checking the updated configuration...")
    subprocess.run(["nix", "flake", "check", "-L"], check=True, pass_fds=(lock,))
    log("Checks passed. Review changes, then run stark boot or stark switch.")


def checkout_deployed() -> bool:
    try:
        revision = (ACTIVE / "stark-source").read_text().strip()
    except (OSError, UnicodeError):
        return False
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    return ACTIVE.samefile(PROFILE) and revision == head


def rebuild(mode: str) -> None:
    checkout = checked_checkout()
    with (
        checkout_lock(checkout) as lock,
        storage.locked(PROFILE.parent) if mode != "build" else nullcontext() as profile,
    ):
        if profile is not None:
            check_prune()
        subprocess.run(
            ["nh", "os", mode, "--diff", "full", "."],
            cwd=checkout,
            check=True,
            pass_fds=(lock,) if profile is None else (lock, profile),
        )


def system_generations() -> tuple[dict[int, Path], int]:
    generations = {
        int(match[1]): link
        for link in PROFILE.parent.glob("system-*-link")
        if (match := re.fullmatch(r"system-([1-9][0-9]*)-link", link.name))
    }
    if not generations:
        raise ValueError("No system generations found.")
    profile = PROFILE.parent / PROFILE.readlink()
    for number, link in generations.items():
        if link == profile:
            return dict(sorted(generations.items())), number
    raise ValueError("Unexpected system profile link.")


def generation_roles(generations: dict[int, Path], profile: int) -> dict[int, list[str]]:
    active = ACTIVE.resolve(strict=True)
    booted = BOOTED.resolve(strict=True)
    roles: dict[int, list[str]] = {}
    for number, link in generations.items():
        target = link.resolve(strict=True)
        roles[number] = []
        if number == profile:
            roles[number].append("profile")
        if target == active:
            roles[number].append("active")
        if target == booted:
            roles[number].append("booted")
    return roles


def protected_generations(roles: dict[int, list[str]], keep: int) -> set[int]:
    return set(sorted(roles)[-keep:]) | {n for n, labels in roles.items() if labels}


@dataclass(frozen=True)
class Generation:
    number: int
    timestamp: str
    roles: list[str]
    previous: int | None
    protected: bool


def generation_rows() -> Iterator[Generation]:
    generations, profile = system_generations()
    roles = generation_roles(generations, profile)
    protected = protected_generations(roles, MIN_GENERATIONS)
    previous = None
    for number, link in generations.items():
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime(link.lstat().st_mtime))
        yield Generation(number, date, roles[number], previous, number in protected)
        previous = number


def list_generations() -> None:
    for row in generation_rows():
        print(f"{row.number}\t{row.timestamp}  {', '.join(row.roles)}".rstrip())


async def diff_output(numbers: list[int], *, color: bool = False) -> str:
    generations, profile = system_generations()
    if len(numbers) > 2 or not all(n in generations for n in numbers):
        raise ValueError("Specify up to two existing generations. See: stark list")
    if len(numbers) < 2:
        selected = numbers[0] if numbers else profile
        previous = max((n for n in generations if n < selected), default=None)
        if previous is None:
            if numbers:
                return "Oldest generation; nothing to compare.\n"
            raise ValueError("No previous system generation.")
        numbers = [previous, selected]
    paths = [generations[n].resolve(strict=True) for n in numbers]
    args = ["dix", "diff", "--full"]
    if color:
        args.append("--color=always")
    process = await asyncio.create_subprocess_exec(
        *args, *paths, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        output, error = await process.communicate()
    except asyncio.CancelledError:
        with suppress(ProcessLookupError):
            process.kill()
        await process.communicate()
        raise
    if process.returncode:
        raise ValueError(error.decode().strip() or f"dix failed (exit {process.returncode}).")
    return output.decode()


def diff(numbers: list[int]) -> None:
    print(asyncio.run(diff_output(numbers)), end="")


def efi_overrides() -> str | None:
    try:
        variables = os.listdir(EFIVARS)
    except OSError:
        return "unavailable"
    if not variables or not EFIVARS.is_mount():
        return "unavailable"
    names = ("LoaderEntryDefault", "LoaderEntryOneShot", "LoaderEntryPreferred")
    guid = "4a67b082-0a4c-41cf-b6c7-440b29bb8c4f"
    return ", ".join(name for name in names if f"{name}-{guid}" in variables) or None


def prune_candidates(keep: int) -> dict[str, Path]:
    if overrides := efi_overrides():
        raise ValueError(f"Cannot prune. EFI boot entry overrides: {overrides}.")
    generations, profile = system_generations()
    roles = generation_roles(generations, profile)
    protected = protected_generations(roles, keep)
    return {str(n): link.readlink() for n, link in generations.items() if n not in protected}


def wait_for_gc() -> None:
    # A GC already scanning profiles may have missed the new roots.
    with (PROFILE.parent.parent / "gc.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)


def delete_generations(remove: dict[str, Path], keep: int, backup: Path) -> None:
    # Nix scans profiles recursively. Hard-link the symlinks to keep their dates too.
    try:
        for number in remove:
            link = PROFILE.with_name(f"system-{number}-link")
            os.link(link, backup / link.name, follow_symlinks=False)
        wait_for_gc()
        if prune_candidates(keep) != remove:
            raise ValueError("Generations changed. Run prune again.")
        subprocess.run(
            [ACTIVE / "sw/bin/nix-env", "--profile", PROFILE, "--delete-generations", *remove],
            check=True,
        )
        subprocess.run([PROFILE / "bin/switch-to-configuration", "boot"], check=True)
    except BaseException as error:
        conflicts = []
        for saved in backup.iterdir():
            link = PROFILE.with_name(saved.name)
            try:
                os.link(saved, link, follow_symlinks=False)
            except FileExistsError:
                if not link.is_symlink() or link.readlink() != saved.readlink():
                    conflicts.append(link.name)
        if conflicts:
            raise ValueError(
                f"{error} Conflicting links: {', '.join(conflicts)}. Saved links kept in "
                f"{backup}. See docs/recovery.md#recover-an-interrupted-prune."
            ) from error
        wait_for_gc()
        shutil.rmtree(backup)
        log("Generations preserved. Verify the boot menu before rebooting.")
        raise
    shutil.rmtree(backup)


def check_prune() -> Path:
    backup = PROFILE.parent / ".stark-prune"
    if backup.exists(follow_symlinks=False):
        raise ValueError(
            f"{backup} exists. Wait for any running prune to finish. "
            "If interrupted, follow docs/recovery.md#recover-an-interrupted-prune."
        )
    return backup


def prune(keep: int, dry_run: bool = False) -> None:
    if keep < MIN_GENERATIONS:
        raise ValueError(f"Keep at least {MIN_GENERATIONS} generations.")
    check_prune()
    remove = prune_candidates(keep)
    if not remove:
        print("Nothing to prune.")
        return
    numbers = ", ".join(remove)
    if dry_run or os.geteuid() != 0:
        print(f"Would remove generations: {numbers}", flush=True)
        if dry_run:
            return
        os.execv(SUDO, [SUDO, sys.executable, "-I", CLI, "prune", str(keep)])
    if input(f"Delete system generations {numbers}? [y/N] ").lower() != "y":
        raise ValueError("Cancelled.")
    with storage.locked(PROFILE.parent):
        backup = check_prune()
        backup.mkdir()
        delete_generations(remove, keep, backup)


def display_path(path: str) -> str:
    return path if path.isprintable() else repr(path)


def persistence_paths(system: storage.SystemState) -> Iterator[Path]:
    for path in system["directories"] + system["files"]:
        yield Path(path).relative_to("/")
    for name in system["sshHostKeys"]:
        yield Path(name)
        yield Path(name + ".pub")
    yield Path(system["loginFile"]).relative_to("/persist")
    user = storage.home_state(storage.policy_text(POLICY / "home-state.json"))
    yield Path(f".Trash-{user.home.stat().st_uid}")
    for path in user.durable:
        yield user.home.relative_to("/") / path


def unclaimed_paths(root: Path, claimed: set[Path]) -> Iterator[Path]:
    parents = {parent for path in claimed for parent in path.parents}

    def visit(parent: int | None, path: Path) -> Iterator[Path]:
        name = root if parent is None else path.name
        fd = os.open(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        try:
            for entry in sorted(os.listdir(fd)):
                child = path / entry
                if child in claimed:
                    continue
                if child in parents:
                    yield from visit(fd, child)
                else:
                    yield child
        finally:
            os.close(fd)

    yield from visit(None, Path())


def inspect_stale() -> None:
    system = storage.system_state(POLICY)
    if os.geteuid() != 0:
        os.execv(SUDO, [SUDO, sys.executable, "-I", CLI, "inspect", "stale"])
    claimed = set(persistence_paths(system))
    mounts = subprocess.check_output(
        [ACTIVE / "sw/bin/findmnt", "-nrR", "-M", storage.PERSIST, "-o", "FSTYPE,FSROOT"]
    )
    volume = system["mounts"]["/persist"]
    if mounts.splitlines() != [f"btrfs /{volume}".encode()]:
        raise ValueError(f"Expected {volume} at /persist with no nested mounts.")
    paths = list(unclaimed_paths(storage.PERSIST, claimed))
    for path in paths:
        print(display_path(str(path)))
    print(f"Unclaimed paths: {len(paths)}")


def inspect_home(outcome: str | None = None) -> None:
    state = keep.inventory(POLICY)
    for entry in state.entries:
        if outcome is None or state.matches(entry, outcome):
            label = state.phase if state.matches(entry, "pending") else entry.label
            print(f"{label}\t{display_path(str(entry.relative))}")


def keep_paths(paths: list[str], dry_run: bool, resume: bool, archive: bool) -> None:
    if sum((resume, archive, bool(paths))) != 1:
        raise ValueError("Specify paths, --resume or --archive.")
    keep.run(paths, dry_run, POLICY, archive, checkout=checked_checkout() if paths else None)


def command_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stark", description=__doc__)
    commands = parser.add_subparsers(required=True)

    for mode, description in {
        "build": "Build NixOS without activating",
        "test": "Activate NixOS until reboot",
        "boot": "Update the system profile and boot menu",
        "switch": "Activate NixOS and update the system profile and boot menu",
    }.items():
        commands.add_parser(mode, help=description).set_defaults(run=rebuild, mode=mode)

    update = commands.add_parser("update", help="Update Tack pins and check without activating")
    update.add_argument("names", nargs="*", metavar="NAME", help="Pins or groups (default: all)")
    update.add_argument("--exclude", action="append", default=[], metavar="NAME")
    update.set_defaults(run=update_pins)

    inspect = commands.add_parser("inspect", help="Inspect storage")
    inspect.set_defaults(run=inspect_home)
    views = inspect.add_subparsers()
    home = views.add_parser("home", help="Show what survives reboot")
    home.add_argument(
        "--filter",
        dest="outcome",
        choices=["clears", "persistent", "pending", "unverified", "generated"],
    )
    views.add_parser("stale", help="Report unclaimed paths under /persist").set_defaults(
        run=inspect_stale
    )

    listings = commands.add_parser("list", help="List system generations or Tack pins")
    listings.set_defaults(run=list_generations)
    targets = listings.add_subparsers()
    targets.add_parser("pins", help="List Tack pins and groups").set_defaults(run=list_pins)

    compare = commands.add_parser("diff", help="Compare system generations")
    compare.add_argument("numbers", type=int, nargs="*", metavar="GEN")
    compare.set_defaults(run=diff)

    clean = commands.add_parser("prune", help="Remove old, unprotected system generations")
    clean.add_argument("keep", nargs="?", type=int, metavar="N", default=MIN_GENERATIONS)
    clean.add_argument("--dry-run", action="store_true", help="List removals without sudo")
    clean.set_defaults(run=prune)

    keep = commands.add_parser("keep", help="Back up and declare home data for the next boot")
    keep.add_argument("paths", nargs="*", metavar="PATH")
    keep.add_argument("--dry-run", action="store_true", help="Review without writing")
    keep.add_argument(
        "--resume", action="store_true", help="Verify mounts and restore after reboot"
    )
    keep.add_argument(
        "--archive", action="store_true", help="Retain the pending backup without restoring"
    )
    keep.set_defaults(run=keep_paths)

    return parser


def dispatch(argv: list[str]) -> None:
    args = vars(command_parser().parse_args(argv))
    run = args.pop("run")
    run(**args)


def main() -> None:
    try:
        if len(sys.argv) == 1 and sys.stdin.isatty() and sys.stdout.isatty():
            from .tui import Browser

            Browser().run()
            return
        dispatch(sys.argv[1:])
    except KeyboardInterrupt:
        log("Cancelled.")
        sys.exit(130)
    except EOFError:
        log("Cancelled: input closed.")
        sys.exit(1)
    except subprocess.CalledProcessError as error:
        code = error.returncode
        if code < 0:
            code = 128 - code
        if code == 130:
            log("Cancelled.")
        else:
            log(
                keep.failure(error)
                if error.stderr
                else f"{Path(error.cmd[0]).name} failed (exit {code})."
            )
        sys.exit(code)
    except ValueError as error:
        sys.exit(str(error))
    except OSError as error:
        log(str(error))
        sys.exit(1)


if __name__ == "__main__":
    main()
