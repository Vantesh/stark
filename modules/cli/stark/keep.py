"""Review a declarative change, then restore only on its verified new mounts."""

import errno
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
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import storage


@dataclass(frozen=True)
class Edit:
    added: list[str]
    dropped: list[str]


@dataclass(frozen=True)
class Restore:
    paths: list[str]


Review = Callable[[Edit | Restore], None]


@dataclass
class Inventory:
    entries: list[storage.Entry]
    saved: set[str]
    phase: str

    def matches(self, entry: storage.Entry, mode: str) -> bool:
        if str(entry.relative) in self.saved:
            if mode == "pending" or (mode == "unverified" and self.phase == "unverified"):
                return True
            if mode == "persistent":
                return False
        return entry.outcome == mode


def check_edit() -> None:
    if pending().with_name("editing").exists(follow_symlinks=False):
        raise ValueError(
            f"Interrupted Keep edit. Compare pending and previous-* in {pending().parent} "
            "with persist.json. See docs/recovery.md#app-data."
        )


@contextmanager
def transaction(*, shared: bool = False) -> Generator[int]:
    with storage.locked(pending().parents[1], shared=shared) as fd:
        check_edit()
        yield fd


def inventory(directory: Path) -> Inventory:
    policy = storage.read_policy(directory)
    saved: set[str] = set()
    state = policy.state.state_home / "stark"
    if state.relative_to(policy.state.home) in policy.state.durable or state.is_dir():
        check_location(policy)
        with transaction(shared=True):
            if pending().is_dir():
                saved = set(pending_paths())
    entries = storage.inventory(policy, *map(Path, saved))
    if not saved:
        return Inventory(entries, saved, "")
    found = {str(e.relative): e for e in entries if str(e.relative) in saved}
    if missing := saved - found.keys():
        for name in sorted(missing):
            entries.append(
                storage.Entry("unverified", Path(name), "Pending path missing or inaccessible")
            )
        return Inventory(entries, saved, "unverified")
    if all(e.label == "durable" for e in found.values()):
        phase = "restore"
    elif all(e.label == "disposable" and not e.blocked for e in found.values()):
        phase = "pending"
    else:
        phase = "unverified"
    return Inventory(entries, saved, phase)


def pending() -> Path:
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "stark/keep/pending"


def check_location(policy: storage.Policy) -> None:
    backup = pending()
    stark_dir = backup.parents[1]
    if (
        stark_dir != policy.state.state_home / "stark"
        or not stark_dir.is_dir()
        or stark_dir.resolve() != stark_dir
        or not policy.on_volume(stark_dir, "/persist")
        or backup.parent.is_symlink()
        or backup.is_symlink()
    ):
        raise ValueError("Expected a persistent Stark state directory without redirected backups.")
    if any(mount.is_relative_to(backup.parent) for mount in policy.table):
        raise ValueError("Unexpected mount in the backup folder.")


def check_closed(*targets: Path) -> None:
    if not targets:
        return
    # Bind mounts and hard links give the same inode several names.
    identities: dict[tuple[int, int], Path] = {}

    def collect(path: Path, root: Path) -> None:
        info = path.lstat()
        identities[info.st_dev, info.st_ino] = root
        if stat.S_ISDIR(info.st_mode):
            for child in path.iterdir():
                collect(child, root)

    for target in targets:
        collect(target, target)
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
            if target := identities.get((info.st_dev, info.st_ino)):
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


def apply_config(
    file: Path, before: str, after: str, paths: list[Path], dropped: set[str], *, quiet: bool
) -> None:
    if file.is_symlink() or file.read_text() != before:
        raise ValueError(f"{file} changed. Review again.")
    write_config(file, after)
    try:
        attr = f'.#nixosConfigurations.{file.parent.name}.config.environment.etc."stark/home-state.json".text'
        output = subprocess.check_output(
            ["nix", "eval", "--no-write-lock-file", "--raw", attr],
            cwd=file.parents[2],
            text=True,
            stderr=subprocess.PIPE if quiet else None,
        )
        proposed = storage.home_state(output)
        if proposed.home != Path.home():
            raise ValueError("No matching home in this checkout.")
        backup = pending()
        if proposed.durable.get(backup.parents[1].relative_to(proposed.home)) != "directory":
            raise ValueError("This checkout does not persist the Keep backup directory.")
        if any(Path(name) in proposed.durable for name in dropped):
            raise ValueError("This checkout still declares a dropped path.")
        for path in paths:
            if proposed.manages(path):
                raise ValueError(f"{path}: Overlaps a managed path in this checkout.")
            kind = "directory" if (backup / path).is_dir() else "file"
            if proposed.durable.get(path) != kind:
                raise ValueError("This checkout does not apply the requested declarations.")
        if file.is_symlink() or file.read_text() != after:
            raise ValueError(f"{file} changed during evaluation. Check the Keep backup.")
    except BaseException:
        if not file.is_symlink() and file.read_text() == after:
            write_config(file, before)
        raise


def stage(
    policy: storage.Policy, hashes: dict[str, str], saved: dict[str, str], backup: Path
) -> None:
    current = pending()
    if not hashes:
        return
    with ThreadPoolExecutor(max_workers=1) as worker:
        backup.mkdir(mode=0o700)
        # Scan /proc once after confirmation, then copy live paths before archived ones.
        check_closed(*(policy.state.home / name for name in hashes if name not in saved))
        for name in sorted(hashes, key=saved.__contains__):
            expected = hashes[name]
            new = name not in saved
            src = (policy.state.home if new else current) / name
            dst = backup / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            # Reflinks share storage but keep the archive independent of future writes.
            subprocess.run(
                ["cp", "-a", "--reflink=auto", "--", src, dst], check=True, stderr=subprocess.PIPE
            )
            copied = worker.submit(fingerprint, dst)
            if new and fingerprint(src)[0] != expected:
                raise ValueError(f"{name} changed during backup. Close the app and retry.")
            if copied.result()[0] != expected:
                raise ValueError(f"Backup verification failed: {name}")
        manifest = {"home": str(policy.state.home), "uid": os.getuid(), "paths": hashes}
        (backup / "manifest.json").write_text(json.dumps(manifest))


def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate JSON key: {name}")
        result[name] = value
    return result


def read_config(file: Path, *, quiet: bool) -> tuple[str, dict[str, dict[str, str]]]:
    if not file.is_file() or file.resolve() != file:
        raise ValueError(
            f'Create and git add {file} with {{"directories":{{}},"files":{{}}}} first.'
        )
    subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", file],
        cwd=file.parents[2],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE if quiet else None,
        check=True,
    )
    before = file.read_text()
    config = json.loads(before, object_pairs_hook=unique_keys)
    if not isinstance(config, dict) or set(config) != {"directories", "files"}:
        raise ValueError(f"Invalid path modes in {file}")
    for items in config.values():
        if not isinstance(items, dict) or not all(
            isinstance(mode, str) and re.fullmatch("0[0-7]{3}", mode) for mode in items.values()
        ):
            raise ValueError(f"Invalid path modes in {file}")
    return before, config


def edit_pending(
    policy: storage.Policy,
    config: dict[str, dict[str, str]],
    saved: dict[str, str],
    dropped: set[str],
) -> dict[str, str]:
    hashes = saved.copy()
    for name in saved:
        path = Path(name)
        if reason := policy.restriction(path):
            raise ValueError(f"{name}: {reason} Restore the pending backup first.")
        backup = pending() / path
        if backup.resolve(strict=True) != backup:
            raise ValueError(f"Redirected backup: {name}")
        items = config["directories" if backup.is_dir() else "files"]
        if items.get(name) != f"{stat.S_IMODE(backup.stat().st_mode):04o}":
            raise ValueError(f"Pending declaration changed: {name}")
        if name in dropped:
            del items[name], hashes[name]
    return hashes


def add_paths(
    policy: storage.Policy,
    config: dict[str, dict[str, str]],
    paths: list[Path],
    hashes: dict[str, str],
    *,
    quiet: bool,
) -> None:
    for path in paths:
        if reason := policy.restriction(path):
            raise ValueError(f"{path}: {reason}")
        if any(storage.overlaps(path, Path(p)) for items in config.values() for p in items):
            raise ValueError(f"Duplicate or overlapping path: {path}")
        target = policy.state.home / path
        kind = "directories" if target.is_dir() else "files"
        mode = f"{stat.S_IMODE(target.stat().st_mode):04o}"
        config[kind][str(path)] = mode
        hashes[str(path)], size = fingerprint(target)
        if not quiet:
            print(f"  + {kind}: {mode} {path} ({size:,} bytes)")
    check_closed(*(policy.state.home / path for path in paths))


def prepare(
    policy: storage.Policy,
    raw: list[str],
    dry_run: bool,
    directory: Path,
    review: Review | None,
    baseline: set[str] | None,
    checkout: Path,
) -> None:
    current = pending()
    saved = pending_paths() if current.exists() else {}
    if baseline is not None and baseline != saved.keys():
        raise ValueError("Pending selection changed. Refresh and try again.")
    # CLI paths are additions; the browser sends the full desired selection.
    baseline = baseline or set()
    dropped = baseline.difference(raw)
    file = checkout / "hosts" / os.uname().nodename / "persist.json"
    before, config = read_config(file, quiet=bool(review))
    hashes = edit_pending(policy, config, saved, dropped)
    home = policy.state.home
    paths = [relative_path(item, home) for item in raw if item not in baseline]
    if not review:
        print(f"Update {file} (paths and permissions):")
    add_paths(policy, config, paths, hashes, quiet=bool(review))
    if not review:
        print(f"Backup: {current}\nKeep these apps closed until restore.")
    if dry_run:
        return
    if review:
        review(Edit([str(path) for path in paths], sorted(dropped)))
    else:
        confirm("Save backup and update configuration?")
    policy = storage.read_policy(directory)
    check_location(policy)
    for path in paths:
        relative_path(str(path), home)
    for path in paths + list(map(Path, saved)):
        if policy.restriction(path):
            raise ValueError(f"Storage changed for {path}. Review again.")
    with publish_backup(policy, hashes, saved, file, before, quiet=bool(review)):
        apply_config(
            file,
            before,
            json.dumps(config, indent=2) + "\n",
            list(map(Path, hashes)),
            dropped,
            quiet=bool(review),
        )
    if not review:
        print("Build with ‘stark boot’ → Restart → Restore with ‘stark keep --resume’.")


@contextmanager
def publish_backup(
    policy: storage.Policy,
    hashes: dict[str, str],
    saved: dict[str, str],
    file: Path,
    before: str,
    *,
    quiet: bool,
) -> Generator[None]:
    current = pending()
    current.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=current.parent) as work:
        backup = Path(work) / "backup"
        stage(policy, hashes, saved, backup)
        marker = current.with_name("editing")
        # The checkout and pending directory cannot be renamed atomically together.
        marker.touch(mode=0o600, exist_ok=False)
        previous = None
        try:
            if saved:
                previous = archive_backup("previous")
            if hashes:
                backup.rename(current)
            subprocess.run(
                ["sync", "-f", current.parent],
                check=True,
                stderr=subprocess.PIPE if quiet else None,
            )
            yield
        except BaseException as error:
            failed = archive_backup("failed") if hashes and not backup.exists() else None
            if previous:
                previous.rename(current)
            if (
                file.is_file(follow_symlinks=False)
                and file.read_text() == before
                and current.is_dir() == bool(saved)
            ):
                marker.unlink()
            message = "Configuration not verified."
            if failed:
                message += f" Backup retained at {failed}."
            if quiet and isinstance(error, Exception):
                raise ValueError(f"{message} {failure(error)}") from error
            print(message)
            raise
        subprocess.run(["sync", "-f", file], check=True)
        marker.unlink()


def failure(error: Exception) -> str:
    if isinstance(error, subprocess.CalledProcessError) and error.stderr:
        text = error.stderr
        if isinstance(text, bytes):
            text = text.decode(errors="replace")
        if text.strip():
            return text.strip().splitlines()[-1]
    return str(error)


def restore_target(policy: storage.Policy, raw: str, digest: str) -> tuple[Path, Path]:
    state = policy.state
    rel = Path(raw)
    current = pending()
    backup = current / rel
    if backup.resolve(strict=True) != current.resolve() / rel:
        raise ValueError("Invalid backup path.")
    if reason := policy.restore_restriction(rel, folder=backup.is_dir()):
        raise ValueError(f"{rel}: {reason}")
    target = state.home / relative_path(raw, state.home)
    if target.is_dir() != backup.is_dir() or fingerprint(backup)[0] != digest:
        raise ValueError(f"Backup or destination changed: {rel}")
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
            try:
                fcntl.ioctl(output, fcntl.FICLONE, source.fileno())
            except OSError as error:
                if error.errno not in (errno.EOPNOTSUPP, errno.ENOTTY, errno.EXDEV, errno.EINVAL):
                    raise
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


def pending_paths() -> dict[str, str]:
    manifest = pending() / "manifest.json"
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError("No pending backup.")
    saved = json.loads(manifest.read_text(), object_pairs_hook=unique_keys)
    if (
        not isinstance(saved, dict)
        or saved.get("home") != str(Path.home())
        or saved.get("uid") != os.getuid()
        or not isinstance(saved.get("paths"), dict)
        or not saved["paths"]
        or any(
            not re.fullmatch(r"[a-zA-Z0-9_.+-]+(?:/[a-zA-Z0-9_.+-]+)*", name)
            or ".." in Path(name).parts
            or str(Path(name)) != name
            or name == "."
            or not isinstance(digest, str)
            for name, digest in saved["paths"].items()
        )
    ):
        raise ValueError("Backup does not match this account.")
    return saved["paths"]


def resume(
    policy: storage.Policy,
    dry_run: bool,
    directory: Path,
    review: Review | None,
) -> None:
    paths = pending_paths()
    targets = [restore_target(policy, raw, digest) for raw, digest in paths.items()]
    check_closed(*(target for _, target in targets))
    for backup, target in targets:
        check_existing(backup, target, root=True)
        if not review:
            print(f"{backup} → {target}")
    if dry_run:
        return
    if review:
        review(Restore(list(paths)))
    else:
        confirm("Restore to these verified mounts?")
    policy = storage.read_policy(directory)
    check_location(policy)
    for raw, digest in paths.items():
        backup, target = restore_target(policy, raw, digest)
        check_closed(target)
        check_existing(backup, target, root=True)
        if fingerprint(target)[0] == digest:
            continue
        restore_missing(backup, target)
        if fingerprint(target)[0] != digest:
            raise ValueError(f"Restore verification failed: {target}")
    archive = archive_backup("restored")
    if not review:
        print(f"Persistent data verified. Backup retained at {archive}")


def run(
    paths: list[str],
    dry_run: bool,
    directory: Path,
    archive: bool,
    review: Review | None = None,
    baseline: set[str] | None = None,
    checkout: Path | None = None,
) -> None:
    policy = storage.read_policy(directory)
    check_location(policy)
    with transaction():
        if archive:
            if not pending().is_dir():
                raise ValueError("No pending backup.")
            print(f"Archive {pending()} without restoring or changing configuration.")
            if not dry_run:
                confirm("Have you recovered the data you need?")
                print(f"Backup retained at {archive_backup('archived')}")
        elif paths or baseline is not None:
            prepare(policy, paths, dry_run, directory, review, baseline, checkout or Path.cwd())
        else:
            resume(policy, dry_run, directory, review)
