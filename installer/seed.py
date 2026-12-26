"""Initialize the newly installed encrypted pool before its first boot."""

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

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
    entries = [line.split(":") for line in (root / "etc/passwd").read_text().splitlines()]
    (account,) = [row for row in entries if row[0] == user]
    relative = Path("home") / login_name(account[5].removeprefix("/home/"))
    home = root / "persist" / relative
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
    if not re.fullmatch(r"\$y\$[./0-9A-Za-z]+\$[./0-9A-Za-z]{22}\$[./0-9A-Za-z]{43}", value):
        raise ValueError("Invalid password hash.")
    return value


def relative_directory(name: object):
    if (
        not isinstance(name, str)
        or "\0" in name
        or any(part in ("", ".", "..") for part in name.split("/"))
    ):
        raise ValueError(f"Invalid relative directory: {name!r}")
    return name


def seed(root: Path, user: str, checkout: Path, account_maps: list[str]):
    persist = root / "persist"
    persist.chmod(0o700)
    (root / ".snapshots").chmod(0o700)
    home = check_home(root, user)
    repo = home / checkout
    require(repo.resolve() == repo and repo.is_dir(), f"Missing or unsafe checkout: {repo}")
    hashed = login_hash(sys.stdin.read())
    copy_state(root, persist, account_maps)
    etc = persist / "etc"
    # Activation can already have created NetworkManager's persistent state.
    etc.mkdir(mode=0o700, exist_ok=True)
    require(not etc.is_symlink(), f"Unsafe directory: {etc}")
    os.chown(etc, 0, 0)
    etc.chmod(0o700)
    mid = root / "etc/machine-id"
    require(mid.resolve() == mid and (not mid.exists() or mid.is_file()), f"Unsafe source: {mid}")
    machine_id = (
        mid.read_text().strip() if mid.exists() and mid.stat().st_size else uuid.uuid4().hex
    )
    require(re.fullmatch("[0-9a-f]{32}", machine_id), "Invalid machine ID")
    with (etc / "machine-id").open("x") as file:
        print(machine_id, file=file)
    fd = os.open(etc / "login", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as login:
        print(hashed, file=login)
    output("sync", "-f", persist)


def copy_state(root: Path, persist: Path, required: list[str]):
    for name in required:
        src = root / relative_directory(name)
        require(
            src.resolve() == src and src.is_file() and src.stat().st_size,
            f"Missing or unsafe {name}",
        )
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
    manifest = json.loads(args.manifest)
    check_target_mounts(args.target, manifest["mounts"])
    require(
        "crypt" in output("lsblk", "-snro", "TYPE", POOL_DEVICE).split(), "Expected encrypted pool"
    )
    seed(args.target, args.user, args.checkout, manifest["accountMaps"])


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Account setup interrupted.") from None
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"{error.cmd[0]} failed (exit {error.returncode})") from None
    except OSError as error:
        raise SystemExit(f"Account setup: {error}") from None
    except ValueError:
        raise SystemExit("Invalid account, mount or persistence data.") from None
