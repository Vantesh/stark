"""Maintain the local NixOS checkout, system profile, and interactive TUI."""

from __future__ import annotations

import argparse
import fcntl
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path

from . import data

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


def enter_checkout() -> None:
    checkout = checkout_path()
    metadata = checkout / ".git"
    invalid = f"Expected a Git checkout at {checkout}."
    if metadata.is_symlink() or not metadata.is_dir():
        raise ValueError(invalid)
    os.chdir(checkout)
    os.environ.pop("TACK_DIR", None)
    for name in subprocess.check_output(
        ["git", "rev-parse", "--local-env-vars"], text=True
    ).split():
        os.environ.pop(name, None)
    try:
        root, git_dir = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel", "--absolute-git-dir"], text=True
        ).splitlines()
    except (subprocess.CalledProcessError, ValueError, OSError):
        raise ValueError(invalid) from None
    if root != str(checkout) or Path(git_dir) != metadata:
        raise ValueError(invalid)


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


def update_pins(names: list[str], exclude: list[str]) -> None:
    if any(name.startswith("-") for name in names + exclude):
        raise ValueError("Pin and group names cannot start with '-'.")
    enter_checkout()
    pins_file(Path.cwd())
    if pins_changed():
        raise ValueError("Commit or stash changes in .tack/ before updating.")
    log("Updating Tack pins...")
    flags = [f"--exclude={name}" for name in exclude]
    tack = "nixpkgs.legacyPackages.x86_64-linux.tack"
    subprocess.run(
        ["nix", "shell", "-f", "./.tack", tack, "-c", "tack", "update", *flags, *names],
        check=True,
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
    subprocess.run(["nix", "flake", "check", "-L"], check=True)
    log("Checks passed. Review changes, then run stark boot or stark switch.")


def checkout_deployed() -> bool:
    return (
        ACTIVE.samefile(PROFILE)
        and source_revision(ACTIVE)
        == subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    )


def rebuild(mode: str) -> None:
    enter_checkout()
    subprocess.run(["nh", "os", mode, "--diff", "full", "."], check=True)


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


def predecessors(generations: dict[int, Path]) -> dict[int, int]:
    ids = list(generations)
    return dict(zip(ids[1:], ids[:-1], strict=True))


def generation_rows() -> Iterator[tuple[int, str, list[str], int | None]]:
    generations, profile = system_generations()
    roles = generation_roles(generations, profile)
    previous = predecessors(generations)
    for number, link in generations.items():
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime(link.lstat().st_mtime))
        yield number, date, roles[number], previous.get(number)


def list_generations() -> None:
    for number, date, roles, _ in generation_rows():
        print(f"{number}\t{date}  {', '.join(roles)}".rstrip())


def diff_output(numbers: list[int]) -> str:
    generations, profile = system_generations()
    if len(numbers) > 2 or not all(n in generations for n in numbers):
        raise ValueError("Specify up to two existing generations. See: stark list")
    if len(numbers) < 2:
        selected = numbers[0] if numbers else profile
        previous = predecessors(generations).get(selected)
        if previous is None:
            if numbers:
                return "Oldest generation; nothing to compare.\n"
            raise ValueError("No previous system generation.")
        numbers = [previous, selected]
    paths = [generations[n].resolve(strict=True) for n in numbers]
    try:
        return subprocess.check_output(
            ["dix", "diff", "--full", *paths], text=True, stderr=subprocess.PIPE
        )
    except subprocess.CalledProcessError as error:
        raise ValueError(
            error.stderr.strip() or f"dix failed (exit {error.returncode})."
        ) from error


def diff(numbers: list[int]) -> None:
    print(diff_output(numbers), end="")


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
    older = list(roles)[:-keep]
    return {str(number): generations[number].readlink() for number in older if not roles[number]}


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
    except BaseException:
        for saved in backup.iterdir():
            link = PROFILE.with_name(saved.name)
            if not link.is_symlink() or link.readlink() != saved.readlink():
                os.link(saved, link, follow_symlinks=False)
        wait_for_gc()
        shutil.rmtree(backup)
        log("Generations preserved. Verify the boot menu before rebooting.")
        raise
    shutil.rmtree(backup)


def prune(keep: int) -> None:
    if keep < MIN_GENERATIONS:
        raise ValueError(f"Keep at least {MIN_GENERATIONS} generations.")
    backup = PROFILE.parent / ".stark-prune"
    blocked = (
        f"{backup} exists. Wait for any running prune to finish. "
        "If interrupted, follow docs/recovery.md#recover-an-interrupted-prune."
    )
    if backup.exists(follow_symlinks=False):
        raise ValueError(blocked)
    remove = prune_candidates(keep)
    if not remove:
        print("Nothing to prune.")
        return
    if os.geteuid() != 0:
        os.execv(SUDO, [SUDO, sys.executable, "-I", CLI, "prune", str(keep)])
    if input(f"Delete system generations {', '.join(remove)}? [y/N] ").lower() != "y":
        raise ValueError("Cancelled.")
    try:
        backup.mkdir()
    except FileExistsError:
        raise ValueError(blocked) from None
    delete_generations(remove, keep, backup)


def failed_units(scope: str) -> str:
    result = subprocess.run(
        ["systemctl", f"--{scope}", "--failed", "--plain", "--no-legend", "--no-pager"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        return "unavailable"
    return (
        ", ".join(line.split()[0] for line in result.stdout.splitlines() if line.strip()) or "none"
    )


def kernel_changed() -> bool | None:
    try:
        if (BOOTED / "kernel-params").read_bytes() != (ACTIVE / "kernel-params").read_bytes():
            return True
        return any(
            (BOOTED / part).resolve(strict=True) != (ACTIVE / part).resolve(strict=True)
            for part in ("kernel", "initrd", "kernel-modules")
        )
    except OSError:
        return None


def source_revision(system: Path) -> str:
    try:
        return (system / "stark-source").read_text().strip()
    except (OSError, UnicodeError):
        return "unknown"


def deployed_source(system: Path) -> str:
    label, _, digest = source_revision(system).partition(":sha256-")
    if label.endswith("-dirty"):
        label = f"{label[:12]}-dirty"
    if digest:
        return f"{label}:{digest[:12]}"
    return label[:12] or "unknown"


def system_paths() -> tuple[tuple[str, Path], ...]:
    return (("active", ACTIVE), ("booted", BOOTED), ("profile", PROFILE))


def print_generations(roles: dict[int, list[str]]) -> None:
    summary = " | ".join(f"{n} ({', '.join(tags)})" for n, tags in roles.items() if tags)
    print("Generations:", summary)
    if not any("active" in tags for tags in roles.values()):
        print("Active system: temporary (no matching generation)")
    sources: dict[str, list[str]] = {}
    for role, system in system_paths():
        src = system / "src"
        path = src.resolve() if src.is_dir() else "unavailable"
        sources.setdefault(f"{deployed_source(system)} {path}", []).append(role)
    for source, tags in sources.items():
        print(f"Source ({'/'.join(tags)}): {source}")


def health() -> dict[str, str]:
    return {
        "EFI boot entry overrides": efi_overrides() or "none",
        "Kernel changes since boot": {True: "yes", False: "no", None: "unavailable"}[
            kernel_changed()
        ],
        "Failed system units": failed_units("system"),
        "Failed user units": failed_units("user"),
    }


def status() -> None:
    generations, number = system_generations()
    roles = generation_roles(generations, number)
    print_generations(roles)
    if "active" not in roles[number]:
        print("The Nix profile differs from the active system.")
    for key, value in health().items():
        print(f"{key}: {value}")
    enter_checkout()
    branch, *changes = subprocess.check_output(["git", "status", "-sb"], text=True).splitlines()
    print(f"Checkout: {branch.removeprefix('## ')} ({len(changes)} changes)")
    if pins_changed():
        print("Update blocked: commit or stash changes in .tack/")


def root_files() -> Iterator[str]:
    root_fstype = subprocess.check_output(
        [ACTIVE / "sw/bin/findmnt", "-nr", "-M", "/", "-o", "FSTYPE"]
    )
    if root_fstype.strip() != b"tmpfs":
        raise ValueError("Expected a tmpfs root.")
    find = [SUDO, ACTIVE / "sw/bin/find", "/", "-xdev"]
    for path in ("/home", "/tmp"):
        find.extend(["-path", path, "-prune", "-o"])
    files = subprocess.check_output([*find, "-type", "f", "-printf", r"%D %p\0"])
    root_device_prefix = f"{Path('/').stat().st_dev} ".encode()
    for entry in files.split(b"\0"):
        if entry.startswith(root_device_prefix):
            yield os.fsdecode(entry.removeprefix(root_device_prefix))


def display_path(path: str) -> str:
    return path if path.isprintable() else repr(path)


def inspect_root(include_saved: bool) -> None:
    """List ephemeral root files outside /home and /tmp."""
    state = data.system_state(POLICY)["state"]
    paths = set(root_files())
    if not include_saved:
        for path in state["requiredMutable"] + state["optionalMutable"]:
            paths.discard("/" + path)
    for path in sorted(paths):
        print(display_path(path))


def persistence_entries(system: data.SystemState) -> Iterator[tuple[str, Path]]:
    for kind, paths in (("directory", system["directories"]), ("file", system["files"])):
        for path in paths:
            when = "initrd " if path in system["initrd"] else ""
            yield when + kind, Path(path).relative_to("/")
    for name in system["sshHostKeys"]:
        yield "SSH host key", Path(name)
        yield "SSH host key", Path(name + ".pub")
    state = system["state"]
    for key in ("requiredMutable", "optionalMutable", "requiredPersistent", "optionalPersistent"):
        for name in state[key]:
            yield key, Path(name)
    for name in (".required", ".lock"):
        yield "metadata", Path(name)
    user = data.home_state(data.policy_text(POLICY / "home-state.json"))
    yield "Trash", Path(f".Trash-{user.home.stat().st_uid}")
    for path, kind in user.durable.items():
        yield f"home {kind}", user.home.relative_to("/") / path


def inspect_persistence() -> None:
    system = data.system_state(POLICY)
    for path, volume in system["mounts"].items():
        print(f"{volume}\t{path}")
    for kind, path in persistence_entries(system):
        base = data.PERSIST if kind in ("metadata", "SSH host key", "Trash") else Path("/")
        print(f"{kind}\t{base / path}")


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
    system = data.system_state(POLICY)
    if os.geteuid() != 0:
        os.execv(SUDO, [SUDO, sys.executable, "-I", CLI, "inspect", "stale"])
    claimed = {path for _, path in persistence_entries(system)}
    mounts = subprocess.check_output(
        [ACTIVE / "sw/bin/findmnt", "-nrR", "-M", data.PERSIST, "-o", "FSTYPE,FSROOT"]
    )
    volume = system["mounts"]["/persist"]
    if mounts.splitlines() != [f"btrfs /{volume}".encode()]:
        raise ValueError(f"Expected {volume} at /persist with no nested mounts.")
    paths = list(unclaimed_paths(data.PERSIST, claimed))
    for path in paths:
        print(display_path(str(path)))
    print(f"Unclaimed paths: {len(paths)}")


def inspect_home(outcome: str | None = None) -> None:
    for entry in data.inventory(POLICY):
        if outcome is None or entry.outcome == outcome:
            print(f"{entry.label}\t{display_path(str(entry.relative))}")


def keep_paths(paths: list[str], dry_run: bool, resume: bool, archive: bool) -> None:
    from . import keep

    if sum((resume, archive, bool(paths))) != 1:
        raise ValueError("Specify paths, --resume or --archive.")
    if paths:
        enter_checkout()
    keep.run(paths, dry_run, POLICY, archive)


def run_tui() -> None:
    from .tui import launch_tui

    launch_tui()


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

    commands.add_parser(
        "check", help="Check generations, boot overrides, units and checkout"
    ).set_defaults(run=status)

    inspect = commands.add_parser("inspect", help="Inspect storage")
    inspect.set_defaults(run=inspect_home)
    views = inspect.add_subparsers()
    home = views.add_parser("home", help="Show what survives reboot")
    home.add_argument("--filter", dest="outcome", choices=["clears", "persistent"])
    views.add_parser("stale", help="Report unclaimed paths under /persist").set_defaults(
        run=inspect_stale
    )
    views.add_parser(
        "persist", help="Show mounts, persistent paths and SSH host keys"
    ).set_defaults(run=inspect_persistence)
    files = views.add_parser("root", help=inspect_root.__doc__)
    files.add_argument("--include-saved", action="store_true")
    files.set_defaults(run=inspect_root)

    listings = commands.add_parser("list", help="List system generations or Tack pins")
    listings.set_defaults(run=list_generations)
    targets = listings.add_subparsers()
    targets.add_parser("pins", help="List Tack pins and groups").set_defaults(run=list_pins)

    compare = commands.add_parser("diff", help="Compare system generations")
    compare.add_argument("numbers", type=int, nargs="*", metavar="GEN")
    compare.set_defaults(run=diff)

    clean = commands.add_parser("prune", help="Remove old, unprotected system generations")
    clean.add_argument("keep", nargs="?", type=int, metavar="N", default=MIN_GENERATIONS)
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
            run_tui()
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
            log(f"{Path(error.cmd[0]).name} failed (exit {code}).")
        sys.exit(code)
    except ValueError as error:
        sys.exit(str(error))
    except OSError as error:
        log(str(error))
        sys.exit(1)


if __name__ == "__main__":
    main()
