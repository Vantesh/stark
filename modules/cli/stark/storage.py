"""Join the running home policy with the kernel's mount table."""

import fcntl
import json
import os
import re
import stat
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TypedDict

PERSIST = Path("/persist")


@contextmanager
def locked(directory: Path, *, shared: bool = False) -> Generator[int]:
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(f"Stark maintenance in progress: {directory}") from error
        yield fd
    finally:
        os.close(fd)


class SystemState(TypedDict):
    loginFile: str
    mounts: dict[str, str]
    directories: list[str]
    files: list[str]
    sshHostKeys: list[str]


@dataclass(frozen=True)
class Entry:
    label: str
    relative: Path
    detail: str = ""
    blocked: str = ""
    folder: bool = False

    @property
    def outcome(self) -> str:
        if self.label in ("durable", "cache"):
            return "persistent"
        if self.label == "disposable":
            return "clears"
        return "generated" if self.label == "generated" else "unverified"


@dataclass(frozen=True)
class Mount:
    fs: str
    root: Path
    device: str


def mounts() -> dict[Path, Mount]:
    result = {}
    for line in Path("/proc/self/mountinfo").read_text(errors="surrogateescape").splitlines():
        fields, _, tail = line.partition(" - ")
        device, root, target = fields.split()[2:5]
        result[unescape(target)] = Mount(tail.split()[0], unescape(root), device)
    return result


def unescape(field: str) -> Path:
    return Path(re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), field))


def backing(path: Path, table: dict[Path, Mount]) -> Mount:
    for parent in (path, *path.parents):
        if parent in table:
            mount = table[parent]
            return Mount(mount.fs, mount.root / path.relative_to(parent), mount.device)
    raise ValueError(f"Unknown mount for {path}")


def overlaps(a: Path, b: Path) -> bool:
    return a.is_relative_to(b) or b.is_relative_to(a)


def safe_relative_path(name: str) -> bool:
    return all(
        part not in (".", "..") and re.fullmatch(r"[a-zA-Z0-9_.+-]+", part)
        for part in name.split("/")
    )


@dataclass(frozen=True)
class HomeState:
    home: Path
    state_home: Path
    durable: dict[Path, str]
    cache: Path
    roots: set[Path]
    generated: set[Path]
    templates: set[Path]
    shared: set[Path]

    @cached_property
    def managed(self) -> set[Path]:
        return self.generated | self.shared

    @cached_property
    def managed_parents(self) -> set[Path]:
        return {parent for path in self.managed for parent in path.parents}

    @cached_property
    def reserved_parents(self) -> set[Path]:
        return self.managed_parents | {p for path in self.durable for p in path.parents}

    def manages(self, path: Path, *, include_durable: bool = False) -> bool:
        parents = self.reserved_parents if include_durable else self.managed_parents
        return path in parents or any(
            p in self.managed or (include_durable and p in self.durable)
            for p in (path, *path.parents)
        )


@dataclass
class Policy:
    state: HomeState
    volumes: dict[str, str]
    table: dict[Path, Mount]

    def on_volume(self, target: Path, base: str) -> bool:
        volume = self.table.get(Path(base))
        relative = target.relative_to("/")
        return (
            volume is not None
            and volume.fs == "btrfs"
            and volume.root == Path("/") / self.volumes[base]
            and backing(target, self.table) == Mount("btrfs", volume.root / relative, volume.device)
            # A later mount over a parent can hide a bind still listed in mountinfo.
            and target.samefile(Path(base) / relative)
        )

    @cached_property
    def mount_parents(self) -> set[Path]:
        return {parent for mount in self.table for parent in mount.parents}

    def temporary(self, path: Path) -> bool:
        target = self.state.home / path
        return (
            target not in self.mount_parents
            and not any(self.state.home / p in self.table for p in (path, *path.parents))
            and backing(target, self.table).fs == "tmpfs"
        )

    def restriction(self, path: Path) -> str:
        if reason := self.declaration_conflict(path):
            return reason
        return "" if self.temporary(path) else "Not an ordinary temporary path."

    def declaration_conflict(self, path: Path) -> str:
        if not any(root in path.parents for root in self.state.roots):
            return "Outside app data. Move personal files to ~/Documents."
        if not safe_relative_path(str(path)):
            return "Unsupported path in the Nix storage policy."
        if path in self.state.shared:
            return "Shared with generated settings. Back up personal settings manually."
        if self.state.manages(path, include_durable=True):
            return "Overlaps a managed path."
        target = self.state.home / path
        saved = PERSIST / target.relative_to("/")
        try:
            saved.lstat()
        except FileNotFoundError:
            if saved.resolve() == saved:
                return ""
        except OSError as error:
            return f"Cannot verify {saved}: {error.strerror}"
        return f"Existing or redirected persistent path: {saved}"

    def restore_restriction(self, path: Path, *, folder: bool) -> str:
        declared = self.state.durable.get(path)
        if declared is None:
            return "Not declared on this system. Run stark boot and reboot first."
        if self.state.manages(path):
            return "Overlaps a managed path on this system."
        target = self.state.home / path
        if (
            declared != ("directory" if folder else "file")
            or target not in self.table
            or not self.on_volume(target, "/persist")
        ):
            return "Path is not mounted from /persist as declared. Run stark boot and reboot first."
        if target in self.mount_parents:
            return "Unexpected nested mount."
        return ""

    def classify(self, path: Path, label: str, *, folder: bool, pending: bool) -> Entry:
        target = self.state.home / path
        if target in self.mount_parents:
            return Entry("unverified", path, "Unexpected nested mount")
        if label == "disposable" and self.temporary(path):
            return Entry(label, path, blocked=self.declaration_conflict(path), folder=folder)
        if label == "cache" and folder and self.on_volume(target, "/var/cache"):
            return Entry(label, path, "/var/cache · outside snapshots", folder=folder)
        if label == "durable":
            if pending:
                if reason := self.restore_restriction(path, folder=folder):
                    return Entry("unverified", path, reason)
            elif not self.on_volume(target, "/persist"):
                return Entry("unverified", path, "Expected durable; check the live mount")
            return Entry(label, path, f"/persist{target}", folder=folder)
        if label == "generated":
            return Entry(label, path, "Generated by Stark")
        if label == "link":
            return Entry(label, path, "Unverified link")
        return Entry("unverified", path, f"Expected {label}; check the live mount")


def policy_text(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"Missing {path}. This command requires modules/system/storage.")
    return path.read_text()


def system_state(directory: Path) -> SystemState:
    system = json.loads(policy_text(directory / "system-state.json"))
    if not SystemState.__required_keys__ <= system.keys():
        raise ValueError("Incomplete system policy in system-state.json.")
    if not {"/persist", "/var/cache"} <= system["mounts"].keys():
        raise ValueError("Incomplete mount policy in system-state.json.")
    return system


def home_state(text: str) -> HomeState:
    state = json.loads(text)
    fields = {"home", "directories", "files", "generated", "templates", "shared", "cache", "roots"}
    if not fields <= state.keys():
        raise ValueError("Incomplete home policy in home-state.json.")
    paths = {Path(d): "directory" for d in state["directories"]}
    paths.update({Path(f): "file" for f in state["files"]})
    generated = set(map(Path, state["generated"]))
    templates = set(map(Path, state["templates"]))
    return HomeState(
        home=Path(state["home"]),
        state_home=Path(state.get("stateHome", Path(state["home"]) / ".local/state")),
        durable=paths,
        cache=Path(state["cache"]),
        roots=set(map(Path, state["roots"])),
        generated=generated | templates,
        templates=templates,
        shared=set(map(Path, state["shared"])),
    )


def read_policy(directory: Path) -> Policy:
    state = home_state(policy_text(directory / "home-state.json"))
    if state.home != Path.home():
        raise ValueError(f"No home policy for {Path.home()}.")
    return Policy(state, system_state(directory)["mounts"], mounts())


def inventory(policy: Policy, *pending: Path) -> list[Entry]:
    state = policy.state
    home, roots = state.home, state.roots
    durable = state.durable
    mounted = {mount.relative_to(home) for mount in policy.table if home in mount.parents}
    awaiting = set(pending)
    branches = roots | state.reserved_parents
    branches.update(parent for path in roots | mounted | awaiting for parent in path.parents)
    labels = dict.fromkeys(durable, "durable") | dict.fromkeys(roots, "disposable")
    labels[state.cache] = "cache"
    results: list[Entry] = []

    def visit(parent: int | None, path: Path, label: str) -> None:
        fd = os.open(
            path if parent is None else path.name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
        )
        try:
            for name in sorted(os.listdir(fd)):
                child = path / name
                relative = child.relative_to(home)
                try:
                    mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
                    kind = labels.get(relative, label)
                    if relative in durable:
                        expected = (
                            stat.S_ISDIR if durable[relative] == "directory" else stat.S_ISREG
                        )
                        if not expected(mode) or relative not in mounted:
                            results.append(Entry("unverified", relative, "Wrong mount or type"))
                            continue
                    elif relative in mounted and relative != state.cache:
                        results.append(Entry("unverified", relative, "Unexpected mount"))
                        continue
                    if stat.S_ISLNK(mode):
                        generated = relative in state.generated and os.readlink(
                            name, dir_fd=fd
                        ).startswith("/nix/store/")
                        kind = "generated" if generated else "link"
                    elif relative in state.templates and stat.S_ISREG(mode):
                        kind = "generated"
                    folder = stat.S_ISDIR(mode)
                    descend = relative in branches and folder and kind != "cache"
                    saved = relative in awaiting
                    if not descend or relative in durable or saved:
                        results.append(
                            policy.classify(relative, kind, folder=folder, pending=saved)
                        )
                    if descend:
                        visit(fd, child, kind)
                except OSError as error:
                    results.append(
                        Entry("unreadable", relative, error.strerror or "Cannot read path")
                    )
        finally:
            os.close(fd)

    visit(None, home, "disposable")
    return results
