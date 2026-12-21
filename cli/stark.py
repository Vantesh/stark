"""Maintain the local NixOS checkout and system profile."""

import argparse
import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import TypedDict

POLICY = Path("/etc/stark")
PERSIST = Path("/persist")
PROFILE = Path("/nix/var/nix/profiles/system")
BOOTED = Path("/run/booted-system")
ACTIVE = Path("/run/current-system")
SUDO = "/run/wrappers/bin/sudo"
EFIVARS = Path("/sys/firmware/efi/efivars")


def log(message: str) -> None:
    print(f"stark: {message}", file=sys.stderr)


def checkout_path() -> Path:
    return Path(os.environ.get("NH_OS_FLAKE") or ".").resolve()


def enter_checkout() -> None:
    checkout = checkout_path()
    metadata = checkout / ".git"
    invalid = f"Expected a Git checkout at {checkout}. Set NH_OS_FLAKE to its root."
    if metadata.is_symlink() or not (metadata.is_dir() or metadata.is_file()):
        sys.exit(invalid)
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
        if root != str(checkout):
            sys.exit(invalid)
        if Path(git_dir) != metadata:
            # A linked worktree's private Git directory points back to its .git file.
            backlink = Path(git_dir) / "gitdir"
            if (backlink.parent / backlink.read_text().removesuffix("\n")).resolve() != metadata:
                sys.exit(invalid)
    except (subprocess.CalledProcessError, ValueError, OSError):
        sys.exit(invalid)


def pins_changed() -> bool:
    return bool(
        subprocess.check_output(["git", "status", "--porcelain", "-unormal", "--", ".tack/"])
    )


def pins_file(checkout: Path) -> Path:
    path = checkout / ".tack/pins.toml"
    if not path.is_file():
        sys.exit(f"Missing {path}. Set NH_OS_FLAKE to a Tack checkout.")
    return path


def list_pins() -> None:
    groups = tomllib.loads(pins_file(checkout_path()).read_text())["inputs"]
    for group, pins in groups.items():
        print(group, *pins, sep="\n")


def update_pins(names: list[str], exclude: list[str]) -> None:
    if any(name.startswith("-") for name in names + exclude):
        sys.exit("Pin and group names cannot start with '-'.")
    enter_checkout()
    pins_file(Path.cwd())
    if pins_changed():
        sys.exit("Commit or stash changes in .tack/ before updating.")
    log("Updating Tack pins…")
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
    log("Checking the updated configuration…")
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
        sys.exit("No system generations found.")
    profile = PROFILE.parent / PROFILE.readlink()
    for number, link in generations.items():
        if link == profile:
            return dict(sorted(generations.items())), number
    sys.exit("Unexpected system profile link.")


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


def list_generations() -> None:
    generations, profile = system_generations()
    roles = generation_roles(generations, profile)
    for number, link in generations.items():
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime(link.lstat().st_mtime))
        print(f"{number}\t{date}  {', '.join(roles[number])}".rstrip())


def diff(numbers: list[int]) -> None:
    generations, profile = system_generations()
    if len(numbers) > 2 or not all(n in generations for n in numbers):
        sys.exit("Specify up to two existing generations. See: stark list")
    if len(numbers) < 2:
        selected = numbers[0] if numbers else profile
        ids = list(generations)
        index = ids.index(selected)
        if not index:
            if numbers:
                print("Oldest generation")
                return
            sys.exit("No previous system generation.")
        numbers = [ids[index - 1], selected]
    paths = [generations[n].resolve(strict=True) for n in numbers]
    subprocess.run(["dix", "diff", "--full", *paths], check=True)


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
        sys.exit(f"Cannot prune. EFI boot entry overrides: {overrides}.")
    generations, profile = system_generations()
    roles = generation_roles(generations, profile)
    return {str(n): generations[n].readlink() for n in list(roles)[:-keep] if not roles[n]}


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
            sys.exit("Generations changed. Run prune again.")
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
    if keep < 5:
        sys.exit("Keep at least five generations.")
    backup = PROFILE.parent / ".stark-prune"
    blocked = (
        f"{backup} exists. Wait for any running prune to finish. "
        "If interrupted, follow docs/recovery.md#recover-an-interrupted-prune."
    )
    if backup.exists(follow_symlinks=False):
        sys.exit(blocked)
    remove = prune_candidates(keep)
    if not remove:
        print("Nothing to prune.")
        return
    if os.geteuid() != 0:
        os.execv(SUDO, [SUDO, sys.executable, "-I", __file__, "prune", str(keep)])
    if input(f"Delete system generations {', '.join(remove)}? [y/N] ").lower() != "y":
        sys.exit("Cancelled.")
    try:
        backup.mkdir()
    except FileExistsError:
        sys.exit(blocked)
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


def kernel_changed() -> bool:
    if (BOOTED / "kernel-params").read_bytes() != (ACTIVE / "kernel-params").read_bytes():
        return True
    return any(
        (BOOTED / part).resolve() != (ACTIVE / part).resolve()
        for part in ("kernel", "initrd", "kernel-modules")
    )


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


def print_generations(roles: dict[int, list[str]]) -> None:
    summary = " | ".join(f"{n} ({', '.join(tags)})" for n, tags in roles.items() if tags)
    print("Generations:", summary)
    if not any("active" in tags for tags in roles.values()):
        print("Active system: temporary (no matching generation)")
    sources: dict[str, list[str]] = {}
    for role, system in (("active", ACTIVE), ("booted", BOOTED), ("profile", PROFILE)):
        src = system / "src"
        path = src.resolve() if src.is_dir() else "unavailable"
        sources.setdefault(f"{deployed_source(system)} {path}", []).append(role)
    for source, tags in sources.items():
        print(f"Source ({'/'.join(tags)}): {source}")


def status() -> None:
    generations, number = system_generations()
    roles = generation_roles(generations, number)
    print_generations(roles)
    if "active" not in roles[number]:
        print("The Nix profile differs from the active system.")
    print("EFI boot entry overrides:", efi_overrides() or "none")
    print("Kernel changes since boot (active system):", "yes" if kernel_changed() else "no")
    for scope in ("system", "user"):
        print(f"Failed {scope} units:", failed_units(scope))
    enter_checkout()
    branch, *changes = subprocess.check_output(["git", "status", "-sb"], text=True).splitlines()
    print(f"Checkout: {branch.removeprefix('## ')} ({len(changes)} changes)")
    if pins_changed():
        print("Update blocked: commit or stash changes in .tack/")


def root_files(exclude: tuple[str, ...]) -> Iterator[str]:
    mount = subprocess.check_output([ACTIVE / "sw/bin/findmnt", "-nr", "-M", "/", "-o", "FSTYPE"])
    if mount.strip() != b"tmpfs":
        sys.exit("Expected a tmpfs root.")
    find = [SUDO, ACTIVE / "sw/bin/find", "/", "-xdev"]
    for path in exclude:
        find.extend(["-path", path, "-prune", "-o"])
    files = subprocess.check_output([*find, "-type", "f", "-printf", r"%D %p\0"])
    # -xdev skips mounted directories but still reports file mounts like /etc/machine-id.
    root = f"{Path('/').stat().st_dev} ".encode()
    for entry in files.split(b"\0"):
        if entry.startswith(root):
            yield os.fsdecode(entry.removeprefix(root))


def display_path(path: str) -> str:
    return path if path.isprintable() else repr(path)


class BootPolicy(TypedDict):
    state: dict[str, list[str]]
    mounts: dict[str, str]
    files: list[str]
    initrd: list[str]
    sshHostKeys: list[str]


class HomePolicy(TypedDict):
    home: str
    directories: list[dict[str, str]]
    files: list[dict[str, str]]


def read_policy(name: str):
    path = POLICY / name
    if not path.is_file():
        sys.exit(f"Missing {path}. This command requires profiles.storage.")
    return json.loads(path.read_text())


def boot_policy() -> BootPolicy:
    boot = read_policy("boot-state.json")
    if "state" not in boot:
        sys.exit("Missing account policy in boot-state.json. Use the running system's Stark CLI.")
    return boot


def inspect_root(include_saved: bool) -> None:
    """List files on the ephemeral root."""
    state = boot_policy()["state"]
    paths = set(root_files(("/tmp", "/var/cache", "/var/log")))
    if not include_saved:
        for path in state["requiredMutable"] + state["optionalMutable"]:
            paths.discard("/" + path)
    for path in sorted(paths):
        print(display_path(path))


def home_paths(user: HomePolicy) -> Iterator[tuple[str, Path]]:
    for entry in user["directories"]:
        yield "directory", Path(entry["directory"])
    for entry in user["files"]:
        yield "file", Path(entry["file"])


def system_entries(boot: BootPolicy) -> Iterator[tuple[str, Path]]:
    directories: dict[str, str] = read_policy("persistence.json")
    for kind, paths in (("directory", directories), ("file", boot["files"])):
        for path in paths:
            when = "initrd " if path in boot["initrd"] else ""
            yield when + kind, Path(path).relative_to("/")
    for name in boot["sshHostKeys"]:
        yield "SSH host key", Path(name)
        yield "SSH host key", Path(name + ".pub")


def persistence_entries(boot: BootPolicy) -> Iterator[tuple[str, Path]]:
    yield from system_entries(boot)
    state = boot["state"]
    for key in ("requiredMutable", "optionalMutable", "requiredPersistent", "optionalPersistent"):
        for name in state[key]:
            yield key, Path(name)
    for name in (".required", ".lock", "installation.json"):
        yield "metadata", Path(name)
    for user in read_policy("home-state.json")["users"].values():
        for kind, path in home_paths(user):
            yield f"home {kind}", Path(user["home"]).relative_to("/") / path


def inspect_persistence() -> None:
    boot = boot_policy()
    for path, volume in boot["mounts"].items():
        print(f"{volume}\t{path}")
    for kind, path in persistence_entries(boot):
        base = PERSIST if kind in ("metadata", "SSH host key") else Path("/")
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
    boot = boot_policy()
    if os.geteuid() != 0:
        os.execv(SUDO, [SUDO, sys.executable, "-I", __file__, "inspect", "stale"])
    claimed = {path for _, path in persistence_entries(boot)}
    mounts = subprocess.check_output(
        [ACTIVE / "sw/bin/findmnt", "-nrR", "-M", PERSIST, "-o", "FSTYPE,FSROOT"]
    )
    if mounts.splitlines() != [b"btrfs /@persist"]:
        sys.exit("Expected @persist at /persist with no nested mounts.")
    paths = list(unclaimed_paths(PERSIST, claimed))
    for path in paths:
        print(display_path(str(path)))
    print(f"Unclaimed paths: {len(paths)}")


def home_label(fd: int, path: Path, mode: int, generated: set[Path], label: str) -> str:
    if not stat.S_ISLNK(mode):
        return label
    if path in generated and os.readlink(path.name, dir_fd=fd).startswith("/nix/store/"):
        return "generated"
    return "link"


def inspect_home() -> None:
    users: dict[str, HomePolicy] = read_policy("home-state.json")["users"]
    home = Path.home()
    user = next((u for u in users.values() if Path(u["home"]) == home), None)
    if not user:
        sys.exit(f"No home policy for {home}.")
    preview: dict[str, list[str]] = read_policy("home-preview.json")
    generated = set(map(Path, preview["generated"]))
    roots = set(map(Path, preview["roots"]))
    durable = {path for _, path in home_paths(user)}
    branches = roots.copy()
    branches |= {p for path in generated | durable | branches for p in path.parents}

    labels = dict.fromkeys(durable, "durable") | dict.fromkeys(roots, "disposable")
    labels[Path(".cache")] = "cache"

    def visit(parent: int | None, path: Path, label: str) -> None:
        # Open one component at a time so a replaced directory can't redirect the scan.
        fd = os.open(
            path if parent is None else path.name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
        )
        try:
            for name in sorted(os.listdir(fd)):
                child = path / name
                relative = child.relative_to(home)
                try:
                    mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
                    kind = home_label(fd, relative, mode, generated, labels.get(relative, label))
                    descend = relative in branches and stat.S_ISDIR(mode) and kind != "cache"
                    if not descend or relative in durable:
                        print(f"{kind}\t{display_path(str(relative))}")
                    if descend:
                        visit(fd, child, kind)
                except OSError:
                    print(f"unreadable\t{display_path(str(relative))}")
        finally:
            os.close(fd)

    visit(None, home, "personal")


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
    update.add_argument(
        "--exclude", action="append", default=[], metavar="NAME", help="Skip a pin or group"
    )
    update.set_defaults(run=update_pins)
    commands.add_parser(
        "check", help="Check generations, boot overrides, units and checkout"
    ).set_defaults(run=status)
    inspect = commands.add_parser("inspect", help="Inspect storage")
    views = inspect.add_subparsers(required=True)
    views.add_parser("home", help="Preview home reset impact").set_defaults(run=inspect_home)
    views.add_parser("stale", help="Report unclaimed paths under /persist").set_defaults(
        run=inspect_stale
    )
    views.add_parser(
        "persist", help="Show mounts, persistent paths and SSH host keys"
    ).set_defaults(run=inspect_persistence)
    files = views.add_parser("root", help=inspect_root.__doc__)
    files.add_argument("--include-saved", action="store_true", help="Include saved mutable files")
    files.set_defaults(run=inspect_root)
    listings = commands.add_parser("list", help="List system generations or Tack pins")
    listings.set_defaults(run=list_generations)
    targets = listings.add_subparsers()
    targets.add_parser("pins", help="List Tack pins and groups").set_defaults(run=list_pins)
    compare = commands.add_parser(
        "diff", help="Compare two generations or a selected generation with its predecessor"
    )
    compare.add_argument("numbers", type=int, nargs="*", metavar="GEN")
    compare.set_defaults(run=diff)
    clean = commands.add_parser("prune", help="Remove old, unprotected system generations")
    clean.add_argument(
        "keep",
        nargs="?",
        type=int,
        metavar="N",
        default=5,
        help="Newest to keep (minimum and default: 5)",
    )
    clean.set_defaults(run=prune)
    return parser


def main() -> None:
    try:
        args = vars(command_parser().parse_args())
        args.pop("run")(**args)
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
    except (OSError, tomllib.TOMLDecodeError, json.JSONDecodeError) as error:
        log(str(error))
        sys.exit(1)


if __name__ == "__main__":
    main()
