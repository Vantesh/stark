"""Discover and generate hosts in the local checkout."""

import json
import os
import re
import secrets
from pathlib import Path

from installer import seed

NIX = ("nix", "--extra-experimental-features", "nix-command flakes")
HOST = json.loads(Path(__file__).with_name("host.json").read_text())
if any(not name.endswith(".nix") or "/" in name for name in HOST["files"]):
    raise SystemExit("Invalid host filenames in installer/host.json.")


def valid_host(directory: Path):
    policy = directory / "persist.json"
    return (
        re.fullmatch(HOST["hostname"], directory.name) is not None
        and not directory.is_symlink()
        and directory.is_dir()
        and not policy.is_symlink()
        and (not policy.exists() or policy.is_file())
        and all(
            not (directory / name).is_symlink() and (directory / name).is_file()
            for name in HOST["files"]
        )
    )


def require_host(directory: Path, location: str):
    if not valid_host(directory):
        raise ValueError(
            f"Invalid host hosts/{directory.name} {location}. "
            f"Expected regular files: {', '.join(HOST['files'])} and persist.json if present."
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


def create_host(host: str, *, desktop: bool = True, hibernate: bool = False):
    if not re.fullmatch(HOST["hostname"], host):
        raise ValueError("Invalid hostname.")
    directory = Path("hosts") / host
    if os.path.lexists(directory):
        require_host(directory, "in the local checkout")
        raise ValueError(f"Host already exists: {host}")
    if seed.output("git", "ls-tree", "refs/heads/main", "--", directory):
        raise ValueError(f"Host already exists on main: {host}")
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
        environment = "\n    ../../modules/desktop" if desktop else ""
        sleep = "\n  systemd.sleep.settings.Sleep.AllowHibernation = true;" if hibernate else ""
        (directory / "default.nix").write_text(
            f"""{{
  imports = [
    ./hardware.nix
    ../../modules/system
    ../../modules/cli{environment}
  ];
  stark.diskId = "{secrets.token_hex(8)}";
  system.stateVersion = "{release}";{sleep}
}}
"""
        )
        (directory / "persist.json").write_text('{"directories":{},"files":{}}\n')
        seed.output("git", "add", "-N", "--", directory)
    except BaseException:
        for name in [*HOST["files"], "persist.json"]:
            (directory / name).unlink(missing_ok=True)
        directory.rmdir()
        raise
    return directory
