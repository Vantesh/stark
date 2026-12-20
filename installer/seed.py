"""Initialize the newly installed encrypted pool before its first boot."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Collection, Iterable
from pathlib import Path

STATE = json.loads(Path(__file__).with_name("state.json").read_text())
POOL_DEVICE = Path("/dev/pool/root")
SWAP_DEVICE = Path("/dev/pool/swap")


def output(*args: str | Path) -> str:
    return subprocess.check_output(args, text=True, stderr=subprocess.PIPE).strip()


def login_name(value: object) -> str:
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", value)
        or value == "root"
    ):
        raise ValueError("Invalid login name.")
    return value


def require(ok: object, reason: str):
    if not ok:
        raise SystemExit(f"@stark {reason}")


def mount_source(path: Path, filesystem: str, fsroot: str):
    fs, root, source = output("findmnt", "-nrv", "-M", path, "-o", "FSTYPE,FSROOT,SOURCE").split()
    if (fs, root) != (filesystem, fsroot):
        raise ValueError(f"Wrong mount: {path}")
    return source


def check_pool_mount(path: Path, subvol: str):
    source = mount_source(path, "btrfs", subvol)
    if not POOL_DEVICE.samefile(source):
        raise ValueError(f"Unexpected pool volume at {path}")
    return source


def check_target_mounts(target: Path):
    mount_source(target, "tmpfs", "/")
    check_pool_mount(target / "home", "/@home")
    return check_pool_mount(target / "nix", "/@nix")


def check_home(root: Path, user: str):
    home = root / "home" / user
    entries = [line.split(":") for line in (root / "etc/passwd").read_text().splitlines()]
    (account,) = [row for row in entries if row[0] == user]
    uid = int(account[2])
    require(
        uid > 0
        and account[5] == "/home/" + user
        and home.resolve() == home
        and home.is_dir()
        and home.stat().st_uid == uid,
        "Wrong home",
    )


def shadow_entries(path: Path, accounts: Collection[str]):
    require(path.resolve() == path and path.is_file(), "Unsafe shadow path")
    info = path.stat()
    require(
        info.st_uid == os.geteuid() and f"{info.st_mode & 0o7777:o}" in STATE["shadowModes"],
        "Unsafe shadow owner or permissions",
    )
    entries = {}
    for line in path.read_text().splitlines():
        fields = line.split(":")
        require(len(fields) == 9 and fields[0] not in entries, "Invalid shadow entry")
        entries[fields[0]] = fields
    require(entries.keys() >= set(accounts), "Incomplete password database")
    for account in accounts:
        password = entries[account][1]
        if password.startswith("$"):
            require(re.fullmatch(r"\$[^$\s]+(?:\$[^$\s]+){2,}", password), "Invalid password hash")
    return entries


def check_files(root: Path, names: Iterable[str]):
    for name in names:
        path = root / relative_directory(name)
        require(
            path.resolve() == path and path.is_file() and path.stat().st_size,
            f"Missing or unsafe {name}",
        )


def state_paths(root: Path) -> list[str]:
    required = STATE["requiredMutable"] + STATE["requiredPersistent"]
    mid = root / "etc/machine-id"
    if mid.exists() and mid.stat().st_size:
        require(re.fullmatch("[0-9a-f]{32}", mid.read_text().strip()), "Invalid machine ID")
    else:
        required.remove("etc/machine-id")
    optional = STATE["optionalMutable"] + STATE["optionalPersistent"]
    required.extend(name for name in optional if (root / name).exists())
    check_files(root, required)
    return required


def directory_mode(mode: object):
    if not isinstance(mode, str) or not re.fullmatch("[0-7]{3,4}", mode):
        raise ValueError(f"Invalid directory mode: {mode!r}")
    return int(mode, 8)


def relative_directory(name: object):
    if (
        not isinstance(name, str)
        or "\0" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
    ):
        raise ValueError(f"Invalid relative directory: {name!r}")
    return name


def persistence_directories(manifest: str) -> dict[str, int]:
    directories = json.loads(manifest)
    if not isinstance(directories, dict) or not directories:
        raise ValueError("Missing persistence directories")
    modes = {}
    for name, mode in directories.items():
        if not name.startswith("/"):
            raise ValueError(f"Expected absolute persistence directory: {name!r}")
        modes[relative_directory(name[1:])] = directory_mode(mode)
    return modes


def credentials(root: Path, user: str):
    shadow = root / "etc/shadow"
    accounts = ("root", user)
    entries = shadow_entries(shadow, accounts)
    for account in accounts:
        if not entries[account][1].startswith("$"):
            role = "Administrator" if account == "root" else "Login"
            print(f"\n  {role} password ({account}) - enter twice", flush=True)
            subprocess.run(
                ["nixos-enter", "--silent", "--root", root, "-c", f"passwd {account}"],
                check=True,
                stderr=sys.stdout,
            )
            entries = shadow_entries(shadow, accounts)
            require(entries[account][1].startswith("$"), "Missing password after passwd")


def prepare_volumes(root: Path, top: Path):
    modes = {"@persist": 0o700, "@tmp": 0o1777, "@log": 0o755, "@cache": 0o755, "@snapshots": 0o700}
    for name in modes:
        path = top / name
        require(path.resolve() == path and not any(path.iterdir()), f"Collision: {path}")
        output("btrfs", "subvolume", "show", path)
    for name, mode in modes.items():
        if name in ("@tmp", "@log", "@cache"):
            source = root / "var" / name[1:]
            if source.exists():
                output("cp", "-a", "--", f"{source}/.", top / name)
        os.chown(top / name, 0, 0)
        (top / name).chmod(mode)


def seed_cache(home: Path, cache: Path):
    users = cache / "users"
    users.mkdir(mode=0o711)
    source = home / ".cache"
    private = users / home.name
    if source.exists() or source.is_symlink():
        require(source.is_dir() and not source.is_symlink(), "Unsafe user cache")
        output("mv", "-T", "--", source, private)
    else:
        private.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    owner = home.stat()
    for path in (source, private):
        os.chown(path, owner.st_uid, owner.st_gid)
        path.chmod(0o700)


def seed_home_roots(home: Path, persist: Path, roots: Iterable[str]):
    # Installation creates Preservation mount points before tmpfs is available.
    for name in roots:
        source = home / relative_directory(name)
        require(source.resolve() == source, f"Unsafe XDG root: {source}")
        if not source.exists():
            continue
        dest = persist / "home" / home.name / name
        require(source.is_dir() and not dest.exists(), f"Unexpected XDG root: {source}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        output("mv", "-T", "--", source, dest)


def seed(root: Path, top: Path, user: str, manifest: str, home_roots: list[str]):
    check_pool_mount(top, "/")
    persist = top / "@persist"
    check_home(root, user)
    directories = persistence_directories(manifest)
    for name in [*directories, "var/tmp", "var/log", "var/cache"]:
        path = root / name
        require(path.resolve() == path and (not path.exists() or path.is_dir()), f"Unsafe /{name}")
    prepare_volumes(root, top)
    credentials(root, user)
    # Every nixos-enter invocation recreates tmpfiles, including the password prompts.
    seed_home_roots(root / "home" / user, persist, home_roots)
    seed_cache(root / "home" / user, top / "@cache")
    required = state_paths(root)
    copy_state(root, persist, directories, required)
    swap_bytes = int(output("lsblk", "-bdno", "SIZE", SWAP_DEVICE))
    (persist / "installation.json").write_text(json.dumps({"swapBytes": swap_bytes}) + "\n")
    if "etc/machine-id" not in required:
        (persist / "etc/machine-id").write_text(uuid.uuid4().hex + "\n")
        required.append("etc/machine-id")
    (persist / ".required").write_text("\n".join(required) + "\n")
    validate_identity(persist)


def validate_identity(persist: Path):
    required = (persist / ".required").read_bytes()
    require(required.endswith(b"\n"), "Truncated .required")
    paths = set(required[:-1].decode().split("\n"))
    mandatory = set(STATE["requiredMutable"] + STATE["requiredPersistent"])
    allowed = mandatory.union(STATE["optionalMutable"], STATE["optionalPersistent"])
    require(mandatory <= paths <= allowed, "Invalid .required file list")
    check_files(persist, paths)
    mid = (persist / "etc/machine-id").read_bytes().rstrip(b"\n")
    require(re.fullmatch(b"[0-9a-f]{32}", mid), "Invalid persistent machine ID")


def copy_state(root: Path, persist: Path, directories: dict[str, int], required: list[str]):
    for name in [*directories, *required]:
        src = root / name
        dst = persist / name
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            output("cp", "-a", src, dst)
        else:
            dst.mkdir(mode=directories[name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("user", type=login_name)
    parser.add_argument("target", type=Path)
    parser.add_argument("manifest")
    parser.add_argument("home_roots", nargs="*")
    args = parser.parse_args()
    require(os.geteuid() == 0, "Account setup requires root")
    device = check_target_mounts(args.target)
    require("crypt" in output("lsblk", "-snro", "TYPE", device).split(), "Expected encrypted pool")
    tmp = tempfile.mkdtemp(dir="/run")
    try:
        output("mount", "-o", "subvolid=5,nodiscard", device, tmp)
        try:
            seed(args.target, Path(tmp), args.user, args.manifest, args.home_roots)
        finally:
            output("umount", tmp)
    finally:
        os.rmdir(tmp)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Account setup interrupted.") from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"@stark {error.cmd[0]} failed (exit {error.returncode})") from None
    except OSError as error:
        raise SystemExit(f"@stark Account setup: {error.strerror}") from None
    except ValueError:
        raise SystemExit("@stark Invalid account, mount or persistence data.") from None
