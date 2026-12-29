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
from collections.abc import Callable, Generator, Iterator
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


def walk(path: Path) -> Iterator[tuple[Path, os.stat_result, bytes]]:
    info = path.lstat()
    if info.st_mode & 0o7000:
        raise ValueError(f"Unsupported special permissions: {path}")
    if stat.S_ISDIR(info.st_mode):
        yield path, info, b"d"
        for child in sorted(path.iterdir()):
            yield from walk(child)
    elif stat.S_ISREG(info.st_mode):
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if info.st_nlink != 1:
                raise ValueError(f"Unsupported hard link: {path}")
            content = hashlib.file_digest(stream, "sha256").digest()
        yield path, info, b"f" + content
    else:
        raise ValueError(f"Unsupported link or special file: {path}")


def fingerprint(
    root: Path, *, index: dict[Path, tuple[int, bytes]] | None = None
) -> tuple[str, int]:
    """During restore, reuse the verified backup hashes to check a partial destination."""
    digest = hashlib.sha256()
    size = 0
    for path, info, content in walk(root):
        relative = path.relative_to(root)
        digest.update(os.fsencode(relative) + b"\0")
        digest.update(stat.S_IMODE(info.st_mode).to_bytes(2))
        digest.update(content)
        if stat.S_ISREG(info.st_mode):
            size += info.st_size
        if index is not None:
            index[relative] = info.st_mode, content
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


def matches(file: Path, text: str) -> bool:
    return file.is_file(follow_symlinks=False) and file.read_text() == text


def exchange(file: Path, other: Path) -> None:
    # Inspect the exact inode displaced, even when an editor saves during the swap.
    subprocess.run(["mv", "-T", "--exchange", "--no-copy", "--", file, other], check=True)


def discard(file: Path, expected: str) -> None:
    # A writer may still have the displaced inode open, even if its contents match.
    with file.open("rb") as stream:
        fcntl.fcntl(stream, fcntl.F_SETSIG, signal.SIGURG)
        fcntl.fcntl(stream, fcntl.F_SETLEASE, fcntl.F_RDLCK)
        if not matches(file, expected):
            raise ValueError(f"Configuration changed. Recover edits from {file}.")
        file.unlink()


def apply_config(
    file: Path, before: str, after: str, paths: list[Path], dropped: set[str], *, quiet: bool
) -> None:
    if not matches(file, before):
        raise ValueError(f"{file} changed. Review again.")
    original = file.with_name(".keep-persist.json")
    with os.fdopen(os.open(original, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as temp:
        temp.write(after)
    exchange(file, original)
    try:
        if not matches(original, before):
            raise ValueError(f"{file} changed. Review again.")
        attr = f'.#nixosConfigurations.{file.parent.name}.config.environment.etc."stark/home-state.json".text'
        output = subprocess.check_output(
            ["nix", "eval", "--no-write-lock-file", "--raw", attr],
            cwd=file.parents[2],
            text=True,
            stderr=subprocess.PIPE if quiet else None,
        )
        proposed = storage.home_state(output)
        if proposed.home != Path.home() or proposed.state_home / "stark" != pending().parents[1]:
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
        subprocess.run(["sync", "-f", file], check=True)
        if not matches(file, after):
            raise ValueError(f"{file} changed during evaluation. Check the Keep backup.")
        discard(original, before)
    except BaseException:
        if original.exists(follow_symlinks=False) and matches(file, after):
            exchange(file, original)
            try:
                discard(original, after)
            except OSError as error:
                raise ValueError(f"Check for outstanding edits in {original}.") from error
        raise
    if not matches(file, after):
        raise ValueError(f"{file} changed during publication. Check the Keep backup.")


def stage(
    policy: storage.Policy, hashes: dict[str, str], saved: dict[str, str], backup: Path
) -> None:
    if not hashes:
        return
    home = policy.state.home
    added = hashes.keys() - saved.keys()
    backup.mkdir(mode=0o700)
    check_closed(*(home / name for name in added))
    copy = ["cp", "-a", "--reflink=auto", "--"]
    with ThreadPoolExecutor(max_workers=1) as worker:
        for name in sorted(added):
            src, dst = home / name, backup / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([*copy, src, dst], check=True, stderr=subprocess.PIPE)
            copied = worker.submit(fingerprint, dst)
            if fingerprint(src)[0] != hashes[name]:
                raise ValueError(f"{name} changed during backup. Close the app and retry.")
            if copied.result()[0] != hashes[name]:
                raise ValueError(f"Backup verification failed: {name}")
    # Only pending has trusted, private parent directories. Keep previous archives independent.
    if retained := sorted(hashes.keys() & saved.keys()):
        subprocess.run(
            ["cp", "-a", "--reflink=auto", "--parents", "--", *retained, backup],
            cwd=pending(),
            check=True,
            stderr=subprocess.PIPE,
        )
        for name in retained:
            if fingerprint(backup / name)[0] != hashes[name]:
                raise ValueError(f"Backup verification failed: {name}")
    manifest = {"home": str(home), "uid": os.getuid(), "paths": hashes}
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
        try:
            subprocess.run(["sync", "-f", current.parent], check=True)
        except BaseException:
            marker.unlink()
            raise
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
                matches(file, before)
                and not file.with_name(".keep-persist.json").exists(follow_symlinks=False)
                and current.is_dir() == bool(saved)
            ):
                subprocess.run(["sync", "-f", file, current.parent], check=True)
                if matches(file, before):
                    marker.unlink()
            message = "Configuration not verified."
            if failed:
                message += f" Backup retained at {failed}."
            if quiet and isinstance(error, Exception):
                raise ValueError(f"{message} {failure(error)}") from error
            print(message)
            raise
        marker.unlink()


def failure(error: Exception) -> str:
    if isinstance(error, subprocess.CalledProcessError) and error.stderr:
        text = error.stderr
        if isinstance(text, bytes):
            text = text.decode(errors="replace")
        if text.strip():
            return text.strip().splitlines()[-1]
    return str(error)


def restore_target(policy: storage.Policy, raw: str, digest: str) -> tuple[Path, Path, bool]:
    state = policy.state
    rel = Path(raw)
    current = pending()
    backup = current / rel
    if backup.resolve(strict=True) != current.resolve() / rel:
        raise ValueError("Invalid backup path.")
    if reason := policy.restore_restriction(rel, folder=backup.is_dir()):
        raise ValueError(f"{rel}: {reason}")
    target = state.home / relative_path(raw, state.home)
    expected: dict[Path, tuple[int, bytes]] = {}
    if target.is_dir() != backup.is_dir() or fingerprint(backup, index=expected)[0] != digest:
        raise ValueError(f"Backup or destination changed: {rel}")
    complete = True
    for path, info, content in walk(target):
        entry = expected.pop(path.relative_to(target), None)
        if entry is None:
            raise ValueError(f"Refusing to overwrite unexpected path: {path}. Backup: {backup}")
        mode, original = entry
        if info.st_mode != mode:
            check_mode(mode, path, info)
            complete = False
        if content != original:
            if path != target or info.st_size:
                raise ValueError(f"Refusing to overwrite existing data: {path}. Backup: {backup}")
            complete = False
    return backup, target, complete and not expected


def check_mode(mode: int, dest: Path, info: os.stat_result) -> None:
    if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
        raise ValueError(f"Unsupported hard link: {dest}")
    if info.st_mode == mode:
        return
    # Accept only the temporary mode recorded for an interrupted restore.
    if info.st_mode == mode | stat.S_IWUSR and (pending() / f".writable-{info.st_ino}").is_file():
        return
    raise ValueError(f"Refusing to overwrite permissions: {dest}. Backup: {pending()}")


@contextmanager
def writable(src: Path, target: Path) -> Generator[None]:
    # Restore permissions on the same inode even if the path is renamed during a copy.
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        original = src.stat().st_mode
        check_mode(original, target, info)
        mode = stat.S_IMODE(original)
        if mode & stat.S_IWUSR:
            yield
            return
        marker = pending() / f".writable-{info.st_ino}"
        marker.touch(mode=0o600)
        os.fchmod(fd, mode | stat.S_IWUSR)
        try:
            yield
        finally:
            os.fchmod(fd, mode)
            marker.unlink()
    finally:
        os.close(fd)


def restore_missing(src: Path, dest: Path) -> None:
    if dest.is_dir():
        with writable(src, dest):
            restore_children(src, dest)
        return
    with writable(src, dest):
        output = dest.open("r+b")
    with output, src.open("rb") as source:
        # Keep the bind inode. Block competing opens from the empty check through the clone.
        fcntl.fcntl(output, fcntl.F_SETSIG, signal.SIGURG)  # Ignored by default, unlike SIGIO.
        fcntl.fcntl(output, fcntl.F_SETLEASE, fcntl.F_WRLCK)
        info = os.fstat(output.fileno())
        if info.st_nlink != 1 or info.st_size:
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
                # Create with the final mode without changing the browser's process-wide umask.
                mode = stat.S_IMODE(child.stat().st_mode)
                subprocess.run(["mkdir", "--", target], check=True, umask=0o777 ^ mode)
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
    targets = []
    for raw, digest in paths.items():
        backup, target, _ = restore_target(policy, raw, digest)
        targets.append(target)
        if not review:
            print(f"{backup} → {target}")
    check_closed(*targets)
    if dry_run:
        return
    if review:
        review(Restore(list(paths)))
    else:
        confirm("Restore to these verified mounts?")
    policy = storage.read_policy(directory)
    check_location(policy)
    check_closed(*targets)
    verify = len(paths) > 1
    for raw, digest in paths.items():
        backup, target, complete = restore_target(policy, raw, digest)
        if complete:
            continue
        # Recheck immediately before writing, even after a long verification.
        policy = storage.read_policy(directory)
        check_location(policy)
        if reason := policy.restore_restriction(Path(raw), folder=backup.is_dir()):
            raise ValueError(f"{raw}: {reason}")
        check_closed(target)
        restore_missing(backup, target)
        verify = True
    # Another app may have changed an earlier target while later ones were restored.
    if verify:
        for raw, digest in paths.items():
            target = policy.state.home / raw
            if fingerprint(target)[0] != digest:
                raise ValueError(f"Restore verification failed: {target}")
    policy = storage.read_policy(directory)
    check_location(policy)
    for raw in paths:
        if reason := policy.restore_restriction(Path(raw), folder=(pending() / raw).is_dir()):
            raise ValueError(f"{raw}: {reason}")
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
            if any(pending().glob(".writable-*")):
                raise ValueError(
                    "Interrupted permission change. Run stark keep --resume before archiving."
                )
            print(f"Archive {pending()} without restoring or changing configuration.")
            if not dry_run:
                confirm("Have you recovered the data you need?")
                print(f"Backup retained at {archive_backup('archived')}")
        elif paths or baseline is not None:
            prepare(policy, paths, dry_run, directory, review, baseline, checkout or Path.cwd())
        else:
            resume(policy, dry_run, directory, review)
