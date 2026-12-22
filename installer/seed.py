"""Initialize the newly installed encrypted pool before its first boot."""

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Iterable
from pathlib import Path

STATE = json.loads(Path(__file__).with_name("state.json").read_text())
POOL_DEVICE = Path("/dev/pool/root")
SWAP_DEVICE = Path("/dev/pool/swap")


def output(*args: str | Path) -> str:
    return subprocess.check_output(args, text=True).strip()


def checkout_path(value: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", value):
        raise ValueError("Expected Projects/repository in the installation plan.")
    return Path(value)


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
        raise SystemExit(reason)


def mount_source(path: Path, filesystem: str, fsroot: str):
    fs, root, source = output("findmnt", "-nrv", "-M", path, "-o", "FSTYPE,FSROOT,SOURCE").split()
    if (fs, root) != (filesystem, fsroot):
        raise ValueError(f"Wrong mount: {path}")
    return source


def check_target_mounts(target: Path, mounts: dict[str, str], *, empty: bool = False):
    mount_source(target, "tmpfs", "/")
    for mount, volume in mounts.items():
        path = target / relative_directory(mount.removeprefix("/"))
        if path.resolve() != path:
            raise ValueError(f"Unsafe mount: {path}")
        source = mount_source(path, "btrfs", "/" + volume)
        if not POOL_DEVICE.samefile(source):
            raise ValueError(f"Unexpected pool volume at {path}")
        if empty and any(path.iterdir()):
            raise ValueError(f"Nonempty volume: {path}")


def check_home(root: Path, user: str):
    relative = Path("home") / user
    home = root / "persist" / relative
    entries = [line.split(":") for line in (root / "etc/passwd").read_text().splitlines()]
    (account,) = [row for row in entries if row[0] == user]
    uid = int(account[2])
    require(
        uid > 0
        and account[5] == f"/{relative}"
        and home.resolve() == home
        and home.is_dir()
        and home.stat().st_uid == uid,
        "Wrong home",
    )
    require(home.stat().st_mode & 0o7777 == 0o700, "Unsafe persistent home permissions")
    return home


def login_hash(value: str) -> str:
    if not re.fullmatch(r"\$y(?:\$[./0-9A-Za-z]+){3}", value):
        raise ValueError("Invalid password hash.")
    return value


def check_credentials(path: Path, user: str, expected: str):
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
        entries[fields[0]] = fields[1]
    require(entries.get("root") == "!", "Expected a locked root password")
    require(entries.get(user) == expected, f"Unexpected password state for {user}")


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


def relative_directory(name: object):
    if (
        not isinstance(name, str)
        or "\0" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
    ):
        raise ValueError(f"Invalid relative directory: {name!r}")
    return name


def set_login_password(root: Path, user: str, hashed: str):
    shadow = root / "etc/shadow"
    check_credentials(shadow, user, "!")
    subprocess.run(
        ["chroot", root, "/nix/var/nix/profiles/system/sw/bin/chpasswd", "-e"],
        input=f"{login_name(user)}:{login_hash(hashed)}\n",
        text=True,
        check=True,
    )


def seed(root: Path, user: str, checkout: Path):
    persist = root / "persist"
    persist.chmod(0o700)
    (root / ".snapshots").chmod(0o700)
    home = check_home(root, user)
    repo = home / checkout
    require(repo.resolve() == repo and repo.is_dir(), f"Missing or unsafe checkout: {repo}")
    hashed = sys.stdin.read()
    set_login_password(root, user, hashed)
    required = state_paths(root)
    copy_state(root, persist, required)
    if "etc/machine-id" not in required:
        with (persist / "etc/machine-id").open("x") as machine_id:
            print(uuid.uuid4().hex, file=machine_id)
        required.append("etc/machine-id")
    with (persist / ".required").open("x") as manifest_file:
        print(*required, sep="\n", file=manifest_file)
    validate_identity(persist, user, hashed)


def validate_identity(persist: Path, user: str, hashed: str):
    required = (persist / ".required").read_bytes()
    require(required.endswith(b"\n"), "Truncated .required")
    paths = set(required[:-1].decode().split("\n"))
    mandatory = set(STATE["requiredMutable"] + STATE["requiredPersistent"])
    allowed = mandatory.union(STATE["optionalMutable"], STATE["optionalPersistent"])
    require(mandatory <= paths <= allowed, "Invalid .required file list")
    check_files(persist, paths)
    check_credentials(persist / "etc/shadow", user, hashed)
    mid = (persist / "etc/machine-id").read_bytes().rstrip(b"\n")
    require(re.fullmatch(b"[0-9a-f]{32}", mid), "Invalid persistent machine ID")


def copy_state(root: Path, persist: Path, required: list[str]):
    for name in required:
        src = root / name
        dst = persist / name
        require(dst.resolve() == dst, f"Unsafe destination: {dst}")
        require(not dst.exists(), f"Collision: {dst}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        output("cp", "-aT", "--update=none-fail", "--", src, dst)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("user", type=login_name)
    parser.add_argument("target", type=Path)
    parser.add_argument("manifest")
    parser.add_argument("checkout", type=checkout_path)
    args = parser.parse_args()
    require(os.geteuid() == 0, "Account setup requires root")
    check_target_mounts(args.target, json.loads(args.manifest)["mounts"])
    require(
        "crypt" in output("lsblk", "-snro", "TYPE", POOL_DEVICE).split(), "Expected encrypted pool"
    )
    seed(args.target, args.user, args.checkout)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Account setup interrupted.") from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"{error.cmd[0]} failed (exit {error.returncode})") from None
    except OSError as error:
        raise SystemExit(f"Account setup: {error.strerror}") from None
    except ValueError:
        raise SystemExit("Invalid account, mount or persistence data.") from None
