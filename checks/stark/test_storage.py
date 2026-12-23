import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.apps.stark import data, keep, stark


@pytest.mark.parametrize("view", ["root", "stale", "persist"])
def test_inspect_requires_storage_before_sudo(tmp_path, monkeypatch, capsys, view):
    monkeypatch.setattr(stark, "POLICY", tmp_path)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with (
        patch("os.execv") as sudo,
        patch("subprocess.check_output") as scan,
        pytest.raises(ValueError, match=r"profiles\.storage"),
    ):
        stark.dispatch(["inspect", view])
    sudo.assert_not_called()
    scan.assert_not_called()
    assert not capsys.readouterr().out


@pytest.fixture
def policy(tmp_path, monkeypatch):
    monkeypatch.setattr(stark, "POLICY", tmp_path)
    system = {
        "directories": ["/var/lib/app"],
        "mounts": {"/persist": "@saved", "/var/cache": "@scratch"},
        "files": ["/etc/example"],
        "initrd": ["/etc/example"],
        "sshHostKeys": ["etc/ssh/custom"],
        "state": {
            "requiredMutable": ["etc/shadow", "etc/passwd"],
            "optionalMutable": ["etc/subuid"],
            "requiredPersistent": [],
            "optionalPersistent": [],
        },
    }
    (tmp_path / "system-state.json").write_text(json.dumps(system))
    return tmp_path


@pytest.mark.usefixtures("policy")
@pytest.mark.parametrize(
    ("args", "expected"),
    [([], ["/etc/new file"]), (["--include-saved"], ["/etc/new file", "/etc/passwd"])],
)
def test_storage_excludes_file_mounts(args, expected, capsys):
    dev = Path("/").stat().st_dev
    files = f"{dev} /etc/passwd\0{dev} /etc/new file\0{dev + 1} /etc/machine-id\0"
    with patch("subprocess.check_output", side_effect=[b"tmpfs\n", files.encode()]) as output:
        stark.dispatch(["inspect", "root", *args])
    mount, scan = output.call_args_list
    assert Path(mount.args[0][0]) == Path("/run/current-system/sw/bin/findmnt")
    assert scan.args[0][:2] == ["/run/wrappers/bin/sudo", Path("/run/current-system/sw/bin/find")]
    assert not {"/var/cache", "/var/log"}.intersection(scan.args[0])
    for path in ("/home", "/tmp"):
        index = scan.args[0].index(path)
        assert scan.args[0][index - 1 : index + 3] == ["-path", path, "-prune", "-o"]
    assert capsys.readouterr().out.splitlines() == expected


@pytest.mark.usefixtures("policy")
def test_storage_refuses_disk_root_before_scanning():
    with (
        patch("subprocess.check_output", return_value=b"btrfs\n") as output,
        pytest.raises(ValueError, match="tmpfs"),
    ):
        stark.dispatch(["inspect", "root"])
    assert output.call_count == 1


@pytest.fixture
def home(policy, monkeypatch):
    path = policy / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    monkeypatch.setenv("XDG_STATE_HOME", str(path / ".state"))
    user = {
        "home": str(path),
        "directories": [".config/editor", ".state/stark", "Projects"],
        "files": [".data/history"],
        "cache": ".local/cache",
        "templates": [],
        "shared": [".config/kdeglobals"],
        "roots": [".config", ".data", ".state"],
        "generated": [".config/editor/settings", ".config/editor/local", ".config/link/file"],
    }
    (policy / "home-state.json").write_text(json.dumps(user))
    mounts = {
        Path("/"): data.Mount("tmpfs", Path("/"), "0:1"),
        Path("/persist"): data.Mount("btrfs", Path("/@saved"), "0:2"),
        Path("/var/cache"): data.Mount("btrfs", Path("/@scratch"), "0:3"),
        path / ".local/cache": data.Mount("btrfs", Path(f"/@scratch{path}/.local/cache"), "0:3"),
    }
    for rel in (".config/editor", ".data/history", ".state/stark", "Projects"):
        mounts[path / rel] = data.Mount(
            "btrfs", Path("/@saved") / path.relative_to("/") / rel, "0:2"
        )
    monkeypatch.setattr(data, "mounts", lambda: mounts)
    return path


def proposed(home):
    return json.loads((home.parent / "home-state.json").read_text())


def test_home_preview(home, capsys):
    for name in (".config/editor", ".state/logs", ".local/cache", "Projects", ".data"):
        (home / name).mkdir(parents=True)
    (home / ".config/disabled").mkdir()
    (home / "Downloads").symlink_to(f"/persist{home}/Downloads")
    (home / ".config/editor/settings").symlink_to("/nix/store/generated")
    (home / ".config/link").symlink_to(home.parent)
    for name in ("note", ".config/editor/local", ".state/logs/latest", ".data/history"):
        (home / name).write_text("private")
    persistent = {
        "durable\t.config/editor",
        "durable\t.config/editor/local",
        "durable\t.data/history",
        "cache\t.local/cache",
        "durable\tProjects",
    }
    clears = {"disposable\t.state/logs", "disposable\t.config/disabled", "disposable\tnote"}
    other = {"generated\t.config/editor/settings", "link\t.config/link", "link\tDownloads"}
    stark.dispatch(["inspect", "home"])
    assert set(capsys.readouterr().out.splitlines()) == persistent | clears | other
    stark.dispatch(["inspect", "home", "--filter", "clears"])
    assert set(capsys.readouterr().out.splitlines()) == clears
    stark.dispatch(["inspect", "home", "--filter", "persistent"])
    assert set(capsys.readouterr().out.splitlines()) == persistent
    assert (home / ".state/logs/latest").read_text() == "private"


def test_home_rejects_wrong_cache_source(home):
    cache = home / ".local/cache"
    cache.mkdir(parents=True)
    data.mounts()[cache] = data.Mount("btrfs", Path(f"/@scratch{home}/.cache"), "0:3")
    assert [(e.relative, e.label) for e in data.inventory(home.parent)] == [
        (Path(".local/cache"), "unverified")
    ]


def test_template_siblings_remain_visible(home):
    preview = home.parent / "home-state.json"
    output = Path(".config/kitty/themes/noctalia.conf")
    preview.write_text(json.dumps(proposed(home) | {"templates": [str(output)]}))
    (home / output.parent).mkdir(parents=True)
    (home / output).write_text("generated")
    kde = Path(".config/kdeglobals")
    (home / kde).touch()
    custom = output.with_name("custom.conf")
    (home / custom).touch()
    entries = {e.relative: e for e in data.inventory(home.parent)}
    assert entries[output].label == "generated"
    assert entries[kde].outcome == "clears"
    assert "Noctalia" in entries[kde].blocked
    assert entries[custom].outcome == "clears"
    assert not entries[custom].blocked
    policy = data.read_policy(home.parent)
    assert policy.restriction(output.parent)
    assert policy.restriction(output)


def test_nested_mount_is_not_disposable(home):
    nested = home / ".data/app/disk"
    nested.mkdir(parents=True)
    data.mounts()[nested] = data.Mount("ext4", Path("/"), "8:1")
    assert [(e.relative, e.label) for e in data.inventory(home.parent)] == [
        (Path(".data/app/disk"), "unverified")
    ]


@pytest.mark.parametrize("volume,device", [("/@saved", "8:1"), ("/@other", "0:2")])
def test_backup_rejects_wrong_device_or_volume(home, volume, device):
    state = home / ".state/stark"
    keep.pending().mkdir(parents=True)
    table = data.mounts()
    table[Path("/persist")] = data.Mount("btrfs", Path(volume), "0:2")
    table[state] = data.Mount("btrfs", Path(volume) / state.relative_to("/"), device)
    with pytest.raises(ValueError, match="persistent"):
        stark.dispatch(["keep", "--archive", "--dry-run"])


@pytest.fixture
def checkout(home, monkeypatch):
    monkeypatch.chdir(home.parent)
    monkeypatch.setattr(data, "PERSIST", home.parent / "persist")
    monkeypatch.setattr(stark, "enter_checkout", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: "y")
    (home / ".state/stark").mkdir(parents=True)
    (home / ".data/app").mkdir(parents=True)
    (home / ".data/app/db").write_text("original")
    file = Path("hosts") / os.uname().nodename / "persist.json"
    file.parent.mkdir(parents=True)
    file.write_text('{"files":{},"directories":{".config/other":"0700"}}')
    with patch("subprocess.run"):  # git ls-files
        yield file


def test_keep_review_does_not_write(checkout, monkeypatch):
    before = checkout.read_text()
    monkeypatch.setattr("builtins.input", lambda _: "n")
    stark.dispatch(["keep", ".data/app", "--dry-run"])
    with pytest.raises(ValueError, match="Cancelled"):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == before
    assert not keep.pending().parent.exists()


def test_keep_rejects_installed_descendant(home, checkout):
    managed = proposed(home)
    managed["generated"].append(".data/app/settings")
    (home.parent / "home-state.json").write_text(json.dumps(managed))
    with pytest.raises(ValueError, match="managed"):
        stark.dispatch(["keep", ".data/app", "--dry-run"])
    assert not keep.pending().parent.exists()


def test_keep_rejects_existing_or_redirected_storage(home, checkout):
    saved = data.PERSIST / home.relative_to("/") / ".data"
    saved.mkdir(parents=True)
    (saved / "app").write_text("previous")
    with pytest.raises(ValueError, match="persistent path"):
        stark.dispatch(["keep", ".data/app", "--dry-run"])
    saved.rename(saved.with_name("old"))
    saved.touch()
    app = next(e for e in data.inventory(home.parent) if e.relative == Path(".data/app"))
    assert app.outcome == "clears"
    assert app.blocked
    saved.unlink()
    saved.symlink_to("elsewhere")
    with pytest.raises(ValueError, match="persistent path"):
        stark.dispatch(["keep", ".data/app", "--dry-run"])
    assert (saved.with_name("old") / "app").read_text() == "previous"


def test_keep_requires_backup_sync(checkout):
    before = checkout.read_text()

    def run(args, **kwargs):
        if args[0] == "sync":
            raise OSError("sync failed")

    with patch("subprocess.run", run), pytest.raises(OSError, match="sync failed"):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == before


@pytest.mark.parametrize(
    "change, error",
    [
        ({"home": "/home/other"}, "No matching"),
        ({"templates": [".data/app/settings"]}, "managed"),
        ({"directories": []}, "backup directory"),
    ],
)
def test_keep_rolls_back_rejected_policy(home, checkout, change, error):
    before = checkout.read_text()
    state = proposed(home) | change
    state["directories"].append(".data/app")
    with (
        patch("subprocess.check_output", return_value=json.dumps(state)),
        pytest.raises(ValueError, match=error),
    ):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == before
    assert not keep.pending().exists()
    assert next(keep.pending().parent.glob("failed-*/.data/app/db")).read_text() == "original"


def test_keep_refuses_conflicts_and_open_files(home, checkout):
    with pytest.raises(ValueError, match="overlapping"):
        stark.dispatch(["keep", ".data/app", ".data/app/db"])
    alias = home / "alias"
    alias.hardlink_to(home / ".data/app/db")
    with alias.open(), pytest.raises(ValueError, match="Close the app"):
        stark.dispatch(["keep", ".data/app"])
    (home / ".data/app/link").symlink_to(home)
    with pytest.raises(ValueError, match="Unsupported link"):
        stark.dispatch(["keep", ".data/app"])
    (home / ".data/history").touch()
    with pytest.raises(ValueError, match="managed"):
        stark.dispatch(["keep", ".data/history"])
    assert not keep.pending().exists()


def keep_and_mount(home, target):
    path = str(target.relative_to(home))
    state = proposed(home)
    if target.is_dir():
        state["directories"].append(path)
    else:
        state["files"].append(path)
    result = json.dumps(state)
    with patch("subprocess.check_output", return_value=result):
        stark.dispatch(["keep", path])
    (home.parent / "home-state.json").write_text(result)
    data.mounts()[target] = data.Mount("btrfs", Path("/@saved") / target.relative_to("/"), "0:2")


def test_keep_resume_checks_mount_and_conflicts(home, checkout, monkeypatch):
    target = home / ".data/app/db"
    target.chmod(0o500)
    keep_and_mount(home, target)
    assert json.loads(checkout.read_text()) == {
        "files": {".data/app/db": "0500"},
        "directories": {".config/other": "0700"},
    }
    target.unlink()
    target.write_text("new")
    target.chmod(0o500)
    with pytest.raises(ValueError, match="overwrite"):
        stark.dispatch(["keep", "--resume"])
    assert target.read_text() == "new"
    target.chmod(0o600)
    target.write_text("")
    with pytest.raises(ValueError, match="permissions"):
        stark.dispatch(["keep", "--resume"])
    target.chmod(0o500)

    def unmount(_):
        table = data.mounts().copy()
        del table[target]
        patcher.setattr(data, "mounts", lambda: table)
        return "y"

    with monkeypatch.context() as patcher:
        patcher.setattr("builtins.input", unmount)
        with pytest.raises(ValueError, match="not mounted"):
            stark.dispatch(["keep", "--resume"])
    assert not target.read_bytes()
    assert keep.pending().is_dir()

    def interrupt(output, operation, source):
        with pytest.raises(BlockingIOError):
            os.close(os.open(target, os.O_RDONLY | os.O_NONBLOCK))
        raise OSError("copy interrupted")

    with (
        patch("fcntl.ioctl", side_effect=interrupt),
        pytest.raises(OSError, match="copy interrupted"),
    ):
        stark.dispatch(["keep", "--resume"])
    assert not target.read_bytes()
    assert target.stat().st_mode & 0o777 == 0o500
    assert keep.pending().is_dir()
    # The sandbox may be tmpfs. The VM exercises the actual Btrfs clone.
    with patch(
        "fcntl.ioctl", side_effect=lambda dest, op, src: os.write(dest.fileno(), os.read(src, 100))
    ):
        stark.dispatch(["keep", "--resume"])
    assert target.read_text() == "original"
    assert target.stat().st_mode & 0o777 == 0o500
    assert next(keep.pending().parent.glob("restored-*/.data/app/db")).read_text() == "original"
    assert not keep.pending().exists()


def test_keep_partial_restore(home, checkout):
    target = home / ".data/app"
    missing = target / "nested/missing"
    missing.parent.mkdir()
    missing.write_text("recover me")
    missing.chmod(0o600)
    missing.parent.chmod(0o500)
    target.chmod(0o500)
    keep_and_mount(home, target)
    target.chmod(0o700)
    missing.parent.chmod(0o700)
    missing.unlink()
    missing.parent.rmdir()
    target.chmod(0o500)
    preview = home.parent / "home-state.json"
    result = preview.read_text()
    preview.write_text(json.dumps(proposed(home) | {"templates": [".data/app/nested/missing"]}))
    with pytest.raises(ValueError, match="managed"):
        stark.dispatch(["keep", "--resume"])
    assert not missing.exists()
    preview.write_text(result)
    backup = keep.pending() / missing.relative_to(home)
    backup.write_text("corrupt")
    with pytest.raises(ValueError, match="Backup or destination changed"):
        stark.dispatch(["keep", "--resume"])
    assert not missing.exists()
    backup.write_text("recover me")
    inode = (target / "db").stat().st_ino

    def interrupt(source, output):
        output.write(source.read(3))
        raise OSError("copy interrupted")

    with (
        patch("shutil.copyfileobj", side_effect=interrupt),
        pytest.raises(OSError, match="interrupted"),
    ):
        stark.dispatch(["keep", "--resume"])
    assert not list(missing.parent.iterdir())
    assert target.stat().st_mode & 0o777 == 0o500
    assert missing.parent.stat().st_mode & 0o777 == 0o500
    stark.dispatch(["keep", "--resume"])
    assert missing.read_text() == "recover me"
    assert missing.stat().st_mode & 0o777 == 0o600
    assert target.stat().st_mode & 0o777 == 0o500
    assert missing.parent.stat().st_mode & 0o777 == 0o500
    assert (target / "db").stat().st_ino == inode


def test_archive_retains_backup(home, monkeypatch):
    keep.pending().mkdir(parents=True)
    (keep.pending() / "saved").write_text("original")
    stark.dispatch(["keep", "--archive", "--dry-run"])
    monkeypatch.setattr("builtins.input", lambda _: "n")
    with pytest.raises(ValueError, match="Cancelled"):
        stark.dispatch(["keep", "--archive"])
    monkeypatch.setattr("builtins.input", lambda _: "y")
    stark.dispatch(["keep", "--archive"])
    assert not keep.pending().exists()
    assert next(keep.pending().parent.glob("archived-*/saved")).read_text() == "original"


def test_home_reports_inaccessible_branch(home, monkeypatch, capsys):
    (home / ".config").mkdir()
    (home / "note").touch()
    original = os.open

    def deny_config(name, *args, **kwargs):
        if name == ".config":
            raise PermissionError
        return original(name, *args, **kwargs)

    monkeypatch.setattr(os, "open", deny_config)
    stark.dispatch(["inspect", "home"])
    assert capsys.readouterr().out.splitlines() == ["unreadable\t.config", "disposable\tnote"]


def test_persistence_includes_system_and_home_files(home, capsys):
    stark.dispatch(["inspect", "persist"])
    assert {
        "@saved\t/persist",
        f"home directory\t{home}/Projects",
        f"Trash\t/persist/.Trash-{home.stat().st_uid}",
        "initrd file\t/etc/example",
        "directory\t/var/lib/app",
        "metadata\t/persist/.required",
        "SSH host key\t/persist/etc/ssh/custom",
        "SSH host key\t/persist/etc/ssh/custom.pub",
        "requiredMutable\t/etc/shadow",
        f"home file\t{home}/.data/history",
        f"home directory\t{home}/.config/editor",
    } <= set(capsys.readouterr().out.splitlines())


def test_stale_tracks_active_policy(home, monkeypatch, capsys):
    policy = home.parent
    root = policy / "persist"
    monkeypatch.setattr(data, "PERSIST", root)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    manifest = policy / "system-state.json"
    for name in (
        ".lock",
        ".required",
        "etc/shadow",
        "etc/subuid",
        "etc/example",
        "etc/ssh/custom",
        "etc/ssh/custom.pub",
        "etc/ssh/old",
        "var/lib/app/db",
        "var/lib/old/data",
        "etc/unknown",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    saved = root / home.relative_to("/")
    (root / f".Trash-{home.stat().st_uid}").mkdir()
    (saved / "Projects").mkdir(parents=True)
    (saved / ".config/editor").mkdir(parents=True)
    (saved / ".config/editor/private").touch()
    (saved / ".data").mkdir()
    (saved / ".data/history").touch()
    (root / "link").symlink_to(home)
    unclaimed = ["etc/ssh/old", "etc/unknown", "link"]
    with patch("subprocess.check_output", return_value=b"btrfs /@saved\n") as output:
        stark.dispatch(["inspect", "stale"])
        assert capsys.readouterr().out.splitlines() == [
            *unclaimed,
            "var/lib/old",
            "Unclaimed paths: 4",
        ]
        assert Path(output.call_args.args[0][0]) == Path("/run/current-system/sw/bin/findmnt")
        system = json.loads(manifest.read_text())
        system["directories"].append("/var/lib/old")
        manifest.write_text(json.dumps(system))
        stark.dispatch(["inspect", "stale"])
        assert capsys.readouterr().out.splitlines() == [*unclaimed, "Unclaimed paths: 3"]
    assert (root / "var/lib/old/data").exists()


@pytest.mark.parametrize(
    "mounts", [b"btrfs /@other\n", b"ext4 /@saved\n", b"btrfs /@saved\nbtrfs /nested\n"]
)
def test_stale_refuses_unexpected_mounts(home, monkeypatch, mounts):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with (
        patch("subprocess.check_output", return_value=mounts),
        pytest.raises(ValueError, match="Expected @saved"),
    ):
        stark.dispatch(["inspect", "stale"])


def test_stale_refuses_symlinked_parent(tmp_path):
    (tmp_path / "home").symlink_to(tmp_path)
    with pytest.raises(NotADirectoryError):
        list(stark.unclaimed_paths(tmp_path, {Path("home/alice")}))
