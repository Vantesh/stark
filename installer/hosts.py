"""Discover and generate hosts in the local checkout."""

import json
import os
import re
from pathlib import Path

from installer import seed

NIX = ("nix", "--extra-experimental-features", "nix-command flakes")
HOST = json.loads(Path(__file__).with_name("host.json").read_text())
CHECKOUT = Path(HOST["checkout"])
if CHECKOUT.is_absolute() or not CHECKOUT.parts or ".." in CHECKOUT.parts:
    raise SystemExit("Expected a home-relative checkout in installer/host.json.")
if any(not name.endswith(".nix") or "/" in name for name in HOST["files"]):
    raise SystemExit("Invalid host filenames in installer/host.json.")


def valid_host(directory: Path):
    return (
        re.fullmatch(HOST["hostname"], directory.name) is not None
        and not directory.is_symlink()
        and directory.is_dir()
        and all(
            not (directory / name).is_symlink() and (directory / name).is_file()
            for name in HOST["files"]
        )
    )


def require_host(directory: Path, location: str):
    if not valid_host(directory):
        raise ValueError(
            f"Invalid host hosts/{directory.name} {location}. "
            f"Expected regular files: {', '.join(HOST['files'])}."
        )


def saved_hosts():
    if Path("hosts").is_symlink():
        raise ValueError("Cannot use a symlink for hosts.")
    return sorted(path.name for path in Path("hosts").glob("*") if valid_host(path))


def state_version():
    release = seed.output(
        *NIX,
        "eval",
        "--raw",
        "--impure",
        "--expr",
        'let main = builtins.fetchGit { url = ./.; ref = "main"; }; '
        'in (import (main + "/.tack") {}).nixpkgs.lib.trivial.release',
    )
    if not re.fullmatch(r"\d{2}\.\d{2}", release):
        raise ValueError("Expected a YY.MM NixOS release on main.")
    return release


def create_host(host: str):
    if not re.fullmatch(HOST["hostname"], host):
        raise ValueError("Invalid hostname.")
    directory = Path("hosts") / host
    if os.path.lexists(directory):
        require_host(directory, "in the local checkout")
        raise ValueError(f"Host already exists: {host}")
    if seed.output("git", "ls-tree", "refs/heads/main", "--", directory):
        raise ValueError(f"Host already exists on main: {host}")
    user = seed.login_name(input("Login name: "))
    release = state_version()
    directory.mkdir(parents=True)  # Reserve the name; never overwrite an existing host.
    try:
        # --no-filesystems alone still probes the running system's Btrfs mounts.
        hardware = seed.output(
            "nixos-generate-config",
            "--root",
            directory,
            "--show-hardware-config",
            "--no-filesystems",
        )
        (directory / "hardware.nix").write_text(hardware + "\n")
        (directory / "default.nix").write_text(
            f"""{{ profiles, ... }}:
{{
  imports = [
    ./hardware.nix
    profiles.storage
    profiles.desktop
  ];
  stark.user = "{user}";
  system.stateVersion = "{release}";
}}
"""
        )
        seed.output("git", "add", "-N", "--", directory)
    except BaseException:
        for name in HOST["files"]:
            (directory / name).unlink(missing_ok=True)
        directory.rmdir()
        raise
    return directory
