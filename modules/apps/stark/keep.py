"""Review a declarative change, then restore only on its verified new mounts."""

import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from . import data


def pending() -> Path:
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "stark/keep/pending"


def check_location(policy: data.Policy) -> None:
    backup = pending()
    stark_dir = backup.parents[1]
    if (
        not stark_dir.is_dir()
        or stark_dir.resolve() != stark_dir
        or not policy.on_volume(stark_dir, "/persist")
        or backup.parent.is_symlink()
        or backup.is_symlink()
    ):
        raise ValueError("Expected a persistent Stark state directory without redirected backups.")
    if any(mount.is_relative_to(backup.parent) for mount in policy.table):
        raise ValueError("Unexpected mount in the backup folder.")


def check_closed(target: Path) -> None:
    # Bind mounts and hard links give the same inode several names.
    identities = set()

    def collect(path: Path) -> None:
        info = path.lstat()
        identities.add((info.st_dev, info.st_ino))
        if stat.S_ISDIR(info.st_mode):
            for child in path.iterdir():
                collect(child)

    collect(target)
    for process in Path("/proc").iterdir():
        if not process.name.isdigit():
            continue
        try:
            descriptors = list((process / "fd").iterdir())
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        for fd in descriptors:
            try:
                info = fd.stat()
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
            if (info.st_dev, info.st_ino) in identities:
                raise ValueError(f"Close the app using {target} (PID {process.name}) first.")


def fingerprint(root: Path) -> tuple[str, int]:
    """Include permissions, empty directories, names and file contents; never traverse links."""
    digest = hashlib.sha256()
    size = 0

    def visit(path: Path) -> None:
        nonlocal size
        mode = path.lstat().st_mode
        digest.update(os.fsencode(path.relative_to(root)) + b"\0")
        if mode & 0o7000:
            raise ValueError(f"Unsupported special permissions: {path}")
        digest.update(stat.S_IMODE(mode).to_bytes(2))
        if stat.S_ISDIR(mode):
            digest.update(b"d")
            for child in sorted(path.iterdir()):
                visit(child)
        elif stat.S_ISREG(mode):
            with path.open("rb") as stream:
                size += os.fstat(stream.fileno()).st_size
                digest.update(b"f" + hashlib.file_digest(stream, "sha256").digest())
        else:
            raise ValueError(f"Unsupported link or special file: {path}")

    visit(root)
    return digest.hexdigest(), size


def relative_path(raw: str, home: Path) -> Path:
    path = Path(raw.removeprefix("~/"))
    if path.is_absolute():
        path = path.relative_to(home)
    if not path.parts or ".." in path.parts or (home / path).resolve(strict=True) != home / path:
        raise ValueError(f"Expected a real path inside {home}: {raw}")
    return path


def confirm(question: str) -> None:
    if input(f"{question} [y/N] ").strip().lower() != "y":
        raise ValueError("Cancelled.")


def write_config(file: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False, mode="w") as temp:
        temp.write(text)
    os.replace(temp.name, file)


def apply_config(file: Path, before: str, after: str, paths: list[Path]) -> None:
    if file.is_symlink() or file.read_text() != before:
        raise ValueError(f"{file} changed. Review again.")
    write_config(file, after)
    try:
        attr = f'.#nixosConfigurations.{file.parent.name}.config.environment.etc."stark/home-state.json".text'
        output = subprocess.check_output(
            ["nix", "eval", "--no-write-lock-file", "--raw", attr], text=True
        )
        proposed = data.home_state(output)
        if proposed.home != Path.home():
            raise ValueError("No matching home in this checkout.")
        if proposed.durable.get(pending().parents[1].relative_to(proposed.home)) != "directory":
            raise ValueError("This checkout does not persist the Keep backup directory.")
        for path in paths:
            if proposed.manages(path):
                raise ValueError(f"{path}: Overlaps a managed path in this checkout.")
            kind = "directory" if (proposed.home / path).is_dir() else "file"
            if proposed.durable.get(path) != kind:
                raise ValueError("This checkout does not apply the requested declarations.")
    except BaseException:
        if file.read_text() == after:
            write_config(file, before)
        raise


def stage(policy: data.Policy, paths: list[Path], hashes: dict[str, str]) -> None:
    root = pending().parent
    root.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as work:
        backup = Path(work) / "backup"
        backup.mkdir(mode=0o700)
        for path in paths:
            src, dst = policy.state.home / path, backup / path
            check_closed(src)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copy2(src, dst, follow_symlinks=False)
            expected = hashes[str(path)]
            if fingerprint(dst)[0] != expected or fingerprint(src)[0] != expected:
                raise ValueError(f"{path} changed during backup. Close the app and retry.")
        manifest = {"home": str(policy.state.home), "uid": os.getuid(), "paths": hashes}
        (backup / "manifest.json").write_text(json.dumps(manifest))
        backup.rename(pending())


def prepare(policy: data.Policy, raw: list[str], dry_run: bool, directory: Path) -> None:
    if pending().exists():
        raise ValueError("A backup is pending. Run stark keep --resume.")
    host = os.uname().nodename
    file = Path("hosts") / host / "persist.json"
    if not file.is_file() or file.resolve() != Path.cwd() / file:
        raise ValueError(
            f'Create and git add {file} with {{"directories":{{}},"files":{{}}}} first.'
        )
    subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", file], stdout=subprocess.DEVNULL, check=True
    )
    before = file.read_text()
    config = json.loads(before)
    if not isinstance(config, dict) or set(config) != {"directories", "files"}:
        raise ValueError(f"Invalid path modes in {file}")
    for items in config.values():
        if not isinstance(items, dict) or not all(
            isinstance(mode, str) and re.fullmatch("0[0-7]{3}", mode) for mode in items.values()
        ):
            raise ValueError(f"Invalid path modes in {file}")
    home = policy.state.home
    paths = [relative_path(item, home) for item in raw]
    hashes: dict[str, str] = {}
    print(f"Add to {file} (paths and permissions):")
    for path in paths:
        if reason := policy.restriction(path):
            raise ValueError(f"{path}: {reason}")
        if any(data.overlaps(path, Path(p)) for items in config.values() for p in items):
            raise ValueError(f"Duplicate or overlapping path: {path}")
        target = home / path
        check_closed(target)
        kind = "directories" if target.is_dir() else "files"
        mode = f"{stat.S_IMODE(target.stat().st_mode):04o}"
        config[kind][str(path)] = mode
        hashes[str(path)], size = fingerprint(target)
        print(f"  + {kind}: {mode} {path} ({size:,} bytes)")
    print(
        f"Backup: {pending()}\nKeep these apps closed. Then run stark boot, reboot and stark keep --resume."
    )
    if dry_run:
        return
    confirm("Save backup and update configuration?")
    policy = data.read_policy(directory)
    check_location(policy)
    for path in paths:
        if policy.restriction(relative_path(str(path), home)):
            raise ValueError(f"Storage changed for {path}. Review again.")
    stage(policy, paths, hashes)
    try:
        subprocess.run(["sync", "-f", pending()], check=True)
        apply_config(file, before, json.dumps(config, indent=2) + "\n", paths)
    except BaseException:
        failed = archive_backup("failed")
        print(f"Configuration not verified. Backup retained at {failed}.")
        raise
    print("Pending: run stark boot, reboot, then stark keep --resume before opening the apps.")


def restore_target(policy: data.Policy, raw: str, digest: str) -> tuple[Path, Path]:
    state = policy.state
    rel = Path(raw)
    declared = state.durable.get(rel)
    if declared is None:
        raise ValueError(f"{rel} is not declared on this system. Run stark boot and reboot first.")
    if state.manages(rel):
        raise ValueError(f"{rel}: Overlaps a managed path on this system.")
    target = state.home / relative_path(raw, state.home)
    backup = pending() / rel
    if str(rel) != raw or backup.resolve(strict=True) != pending().resolve() / rel:
        raise ValueError("Invalid backup path.")
    kind = "directory" if backup.is_dir() else "file"
    if declared != kind or policy.classify(rel, "durable").label != "durable":
        raise ValueError(f"{rel} is not mounted from /persist. Run stark boot and reboot first.")
    if any(target in mount.parents for mount in policy.table):
        raise ValueError(f"Unexpected nested mount in {target}.")
    if target.is_dir() != backup.is_dir() or fingerprint(backup)[0] != digest:
        raise ValueError(f"Backup or destination changed: {rel}")
    check_closed(target)
    check_existing(backup, target, root=True)
    return backup, target


def check_existing(src: Path, dest: Path, *, root: bool = False) -> None:
    if src.exists() and src.lstat().st_mode == dest.lstat().st_mode:
        if src.is_dir():
            for child in dest.iterdir():
                check_existing(src / child.name, child)
            return
        if (root and dest.stat().st_size == 0) or fingerprint(src) == fingerprint(dest):
            return
    raise ValueError(f"Refusing to overwrite existing data or permissions: {dest}. Backup: {src}")


@contextmanager
def writable(target: Path) -> Generator[None]:
    # Restore permissions on the same inode even if the path is renamed during a copy.
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        mode = stat.S_IMODE(os.fstat(fd).st_mode)
        if mode & stat.S_IWUSR:
            yield
            return
        os.fchmod(fd, mode | stat.S_IWUSR)
        try:
            yield
        finally:
            os.fchmod(fd, mode)
    finally:
        os.close(fd)


def restore_missing(src: Path, dest: Path) -> None:
    if dest.is_dir():
        with writable(dest):
            restore_children(src, dest)
        return
    with writable(dest):
        output = dest.open("r+b")
    with output, src.open("rb") as source:
        # Keep the bind inode. Block competing opens from the empty check through the clone.
        fcntl.fcntl(output, fcntl.F_SETSIG, signal.SIGURG)  # Ignored by default, unlike SIGIO.
        fcntl.fcntl(output, fcntl.F_SETLEASE, fcntl.F_WRLCK)
        if os.fstat(output.fileno()).st_size:
            raise ValueError(f"Refusing to overwrite {dest}")
        fcntl.ioctl(output, fcntl.FICLONE, source.fileno())


def publish_file(src: Path, dest: Path) -> None:
    # An unnamed file disappears on interruption. linkat never replaces an existing entry.
    directory = os.open(dest.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as output, src.open("rb") as source:
            shutil.copyfileobj(source, output)
            output.flush()
            temporary = f"/proc/self/fd/{fd}"
            shutil.copystat(src, temporary)
            os.link(temporary, dest.name, dst_dir_fd=directory)
    finally:
        os.close(directory)


def restore_children(src: Path, dest: Path) -> None:
    for child in src.iterdir():
        target = dest / child.name
        if target.is_symlink():
            raise ValueError(f"Unexpected link: {target}")
        if child.is_dir():
            if not target.exists():
                target.mkdir(mode=0o700)
                shutil.copystat(child, target)
            restore_missing(child, target)
        elif not target.exists():
            publish_file(child, target)


def archive_backup(label: str) -> Path:
    backup = pending()
    archive = backup.with_name(f"{label}-{backup.stat().st_mtime_ns}")
    backup.rename(archive)
    return archive


def resume(policy: data.Policy, dry_run: bool, directory: Path) -> None:
    manifest = pending() / "manifest.json"
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError("No pending backup.")
    saved = json.loads(manifest.read_text())
    if (
        not isinstance(saved, dict)
        or saved.get("home") != str(policy.state.home)
        or saved.get("uid") != os.getuid()
        or not isinstance(saved.get("paths"), dict)
        or not saved["paths"]
    ):
        raise ValueError("Backup does not match this account.")
    for raw, digest in saved["paths"].items():
        backup, target = restore_target(policy, raw, digest)
        print(f"{backup} → {target}")
    if dry_run:
        return
    confirm("Restore to these verified mounts?")
    policy = data.read_policy(directory)
    check_location(policy)
    for raw, digest in saved["paths"].items():
        backup, target = restore_target(policy, raw, digest)
        if fingerprint(target)[0] == digest:
            continue
        restore_missing(backup, target)
        if fingerprint(target)[0] != digest:
            raise ValueError(f"Restore verification failed: {target}")
    archive = archive_backup("restored")
    print(f"Persistent data verified. Backup retained at {archive}")


def run(paths: list[str], dry_run: bool, directory: Path, archive: bool) -> None:
    policy = data.read_policy(directory)
    check_location(policy)
    if archive:
        if not pending().is_dir():
            raise ValueError("No pending backup.")
        print(f"Archive {pending()} without restoring or changing configuration.")
        if not dry_run:
            confirm("Have you recovered the data you need?")
            print(f"Backup retained at {archive_backup('archived')}")
    elif paths:
        prepare(policy, paths, dry_run, directory)
    else:
        resume(policy, dry_run, directory)
