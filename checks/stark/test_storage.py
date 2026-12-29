import errno
import json
import os
import signal
import subprocess
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.cli.stark import keep, stark, storage


def test_inspect_requires_storage_before_sudo(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(stark, "POLICY", tmp_path)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with (
        patch("os.execv") as sudo,
        patch("subprocess.check_output") as scan,
        pytest.raises(ValueError, match=r"modules/system/storage"),
    ):
        stark.dispatch(["inspect", "stale"])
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
        "sshHostKeys": ["etc/ssh/custom"],
        "loginFile": "/persist/etc/login",
    }
    (tmp_path / "system-state.json").write_text(json.dumps(system))
    return tmp_path


@pytest.fixture
def home(policy, monkeypatch):
    path = policy / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    monkeypatch.setenv("XDG_STATE_HOME", str(path / ".state"))
    user = {
        "home": str(path),
        "stateHome": str(path / ".state"),
        "directories": [".config/editor", "Projects"],
        "files": [".data/history"],
        "cache": ".local/cache",
        "templates": [],
        "shared": [".config/kdeglobals"],
        "roots": [".config", ".data", ".state"],
        "generated": [".config/editor/settings", ".config/editor/local", ".config/link/file"],
    }
    (policy / "home-state.json").write_text(json.dumps(user))
    mounts = {
        Path("/"): storage.Mount("tmpfs", Path("/"), "0:1"),
        Path("/persist"): storage.Mount("btrfs", Path("/@saved"), "0:2"),
        Path("/var/cache"): storage.Mount("btrfs", Path("/@scratch"), "0:3"),
        path / ".local/cache": storage.Mount("btrfs", Path(f"/@scratch{path}/.local/cache"), "0:3"),
    }
    for rel in (".config/editor", ".data/history", ".state/stark", "Projects"):
        mounts[path / rel] = storage.Mount(
            "btrfs", Path("/@saved") / path.relative_to("/") / rel, "0:2"
        )
    monkeypatch.setattr(storage, "mounts", lambda: mounts)
    # Model each bind's live inode separately from the recorded mount table.
    monkeypatch.setattr(
        Path, "samefile", lambda self, other: self in mounts or self.parent in mounts
    )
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
    stark.dispatch(["inspect", "home", "--filter", "generated"])
    assert capsys.readouterr().out == "generated\t.config/editor/settings\n"
    assert (home / ".state/logs/latest").read_text() == "private"


def test_home_rejects_wrong_cache_source(home):
    cache = home / ".local/cache"
    cache.mkdir(parents=True)
    storage.mounts()[cache] = storage.Mount("btrfs", Path(f"/@scratch{home}/.cache"), "0:3")
    assert [(e.relative, e.label) for e in keep.inventory(home.parent).entries] == [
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
    entries = {e.relative: e for e in keep.inventory(home.parent).entries}
    assert entries[output].label == "generated"
    assert entries[kde].outcome == "clears"
    assert entries[kde].blocked
    assert entries[custom].outcome == "clears"
    assert not entries[custom].blocked
    policy = storage.read_policy(home.parent)
    assert policy.restriction(output.parent)
    assert policy.restriction(output)


@pytest.mark.parametrize("fs", ["ext4", "tmpfs"])
def test_nested_mount_is_not_disposable(home, fs):
    nested = home / ".data/app/disk"
    nested.mkdir(parents=True)
    storage.mounts()[nested] = storage.Mount(fs, Path("/"), "8:1")
    assert storage.read_policy(home.parent).restriction(Path(".data/app"))
    assert storage.read_policy(home.parent).restriction(Path(".data/app/disk/child"))
    assert [(e.relative, e.label) for e in keep.inventory(home.parent).entries] == [
        (Path(".data/app/disk"), "unverified")
    ]


@pytest.mark.parametrize("name", [".local/cache", "Projects"])
def test_nested_mount_invalidates_persistent_tree(home, name):
    nested = home / name / "other"
    nested.mkdir(parents=True)
    storage.mounts()[nested] = storage.Mount("tmpfs", Path("/"), "0:5")
    entries = {str(e.relative): e.label for e in keep.inventory(home.parent).entries}
    assert entries[name] == "unverified"


def test_home_rejects_wrong_bind_types(home):
    (home / ".data/history").mkdir(parents=True)
    (home / "Projects").touch()
    entries = {str(e.relative): e.label for e in keep.inventory(home.parent).entries}
    assert entries == {"Projects": "unverified", ".data/history": "unverified"}


def test_keep_rejects_durable_ancestors_and_descendants(home):
    state = proposed(home)
    state["directories"].append(".data/app/db")
    (home.parent / "home-state.json").write_text(json.dumps(state))
    policy = storage.read_policy(home.parent)
    for name in (".data/app", ".data/app/db", ".data/app/db/file"):
        assert "managed" in policy.restriction(Path(name))
    assert not policy.restriction(Path(".data/app/db2"))


@pytest.mark.parametrize("volume,device", [("/@saved", "8:1"), ("/@other", "0:2")])
def test_backup_rejects_wrong_device_or_volume(home, volume, device):
    state = home / ".state/stark"
    keep.pending().mkdir(parents=True)
    table = storage.mounts()
    table[Path("/persist")] = storage.Mount("btrfs", Path(volume), "0:2")
    table[state] = storage.Mount("btrfs", Path(volume) / state.relative_to("/"), device)
    with pytest.raises(ValueError, match="persistent"):
        stark.dispatch(["keep", "--archive", "--dry-run"])


@pytest.fixture
def checkout(home, monkeypatch):
    monkeypatch.chdir(home.parent)
    monkeypatch.setattr(storage, "PERSIST", home.parent / "persist")
    monkeypatch.setattr(stark, "checked_checkout", lambda: home.parent)
    monkeypatch.setattr("builtins.input", lambda _: "y")
    (home / ".state/stark").mkdir(parents=True)
    state = proposed(home)
    state["directories"].append(".state/stark")
    (home.parent / "home-state.json").write_text(json.dumps(state))
    (home / ".data/app").mkdir(parents=True)
    (home / ".data/app/db").write_text("original")
    file = Path("hosts") / os.uname().nodename / "persist.json"
    file.parent.mkdir(parents=True)
    file.write_text('{"files":{},"directories":{".config/other":"0700"}}')
    run = subprocess.run

    def run_local(args, **kwargs):
        if args[0] not in ("git", "sync"):
            return run(args, **kwargs)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", run_local)
    return file


def test_host_manifests_have_unique_keys():
    for path in (Path(__file__).parents[2] / "hosts").glob("*/persist.json"):
        json.loads(path.read_text(), object_pairs_hook=keep.unique_keys)


def test_storage_paths():
    assert storage.safe_relative_path(".config/app-1/data_v2+backup")
    for name in ("", ".", "..", "/root", "a/", "a//b", "a/./b", "a/../b", "a b"):
        assert not storage.safe_relative_path(name)


def test_keep_duplicate_keys(checkout):
    before = '{"directories":{},"files":{".config/key":"0600",".config/key":"0644"}}'
    checkout.write_text(before)
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == before


def test_keep_review_does_not_write(checkout, monkeypatch):
    before = checkout.read_text()
    monkeypatch.setattr("builtins.input", lambda _: "n")
    stark.dispatch(["keep", ".data/app", "--dry-run"])
    with pytest.raises(ValueError, match="Cancelled"):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == before
    assert not keep.pending().parent.exists()


def test_keep_in_app_review(home, checkout, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("unexpected CLI prompt"))
    before = checkout.read_text()

    def review(change):
        assert change == keep.Edit([".data/app"], [])
        assert checkout.read_text() == before
        assert not keep.pending().exists()

    state = proposed(home)
    state["directories"].append(".data/app")
    with patch("subprocess.check_output", return_value=json.dumps(state)):
        keep.run([".data/app"], False, stark.POLICY, False, review=review)
    assert (keep.pending() / ".data/app/db").read_text() == "original"
    assert ".data/app" in json.loads(checkout.read_text())["directories"]
    assert not capsys.readouterr().out


@pytest.mark.parametrize(
    "change,error", [("modified", "changed during backup"), ("opened", "Close the app")]
)
def test_save_rechecks_all_apps_after_review(home, checkout, change, error):
    preferences = home / ".data/preferences"
    preferences.write_text("dark")
    before = checkout.read_text()

    def review(_change):
        if change == "opened":
            stack.enter_context(preferences.open())
        else:
            preferences.write_text("light")

    with ExitStack() as stack, pytest.raises(ValueError, match=error):
        keep.run([".data/app", ".data/preferences"], False, stark.POLICY, False, review)
    assert not keep.pending().exists()
    assert checkout.read_text() == before


@pytest.fixture
def pending_app(home, checkout, monkeypatch):
    checkout = checkout.absolute()

    def evaluate(*args, **kwargs):
        state = proposed(home)
        for kind, items in json.loads(checkout.read_text()).items():
            state[kind].extend(items)
        return json.dumps(state)

    initial = json.loads(checkout.read_text())
    with patch("subprocess.check_output", evaluate):
        with monkeypatch.context() as caller:
            caller.chdir(home)
            stark.dispatch(["keep", ".data/app"])
            assert Path.cwd() == home
            assert not (home / "hosts").exists()
        assert ".data/app" in json.loads(checkout.read_text())["directories"]
        yield initial


def test_edit_pending_and_reset(home, checkout, pending_app):
    (home / ".data/preferences").write_text("dark")

    reviews = []

    def save(*paths):
        keep.run(list(paths), False, stark.POLICY, False, reviews.append, set(keep.pending_paths()))

    before = checkout.read_text()
    with (
        patch("subprocess.check_output", return_value=json.dumps(proposed(home))),
        pytest.raises(ValueError, match="not verified"),
    ):
        save(".data/preferences")
    assert checkout.read_text() == before
    assert (keep.pending() / ".data/app/db").read_text() == "original"
    save(".data/app", ".data/preferences")
    assert set(keep.pending_paths()) == {".data/app", ".data/preferences"}
    previous = next(keep.pending().parent.glob("previous-*/.data/app/db"))
    previous.write_text("archive only")
    assert (keep.pending() / ".data/app/db").read_text() == "original"
    save(".data/preferences")
    assert reviews[-1] == keep.Edit([], [".data/app"])
    assert json.loads(checkout.read_text())["directories"] == pending_app["directories"]
    assert (keep.pending() / ".data/preferences").read_text() == "dark"
    save()
    assert reviews[-1] == keep.Edit([], [".data/preferences"])
    assert not keep.pending().exists()
    assert json.loads(checkout.read_text()) == pending_app
    assert (home / ".data/app/db").read_text() == "original"
    assert (home / ".data/preferences").read_text() == "dark"


def test_pending_cli(home, pending_app, capsys):
    stark.dispatch(["inspect", "home", "--filter", "pending"])
    assert capsys.readouterr().out == "pending\t.data/app\n"
    (home / ".data/app").rename(home / ".data/gone")
    stark.dispatch(["inspect", "home", "--filter", "unverified"])
    assert "unverified\t.data/app\n" in capsys.readouterr().out


def test_keep_rejects_installed_descendant(home, checkout):
    managed = proposed(home)
    managed["generated"].append(".data/app/settings")
    (home.parent / "home-state.json").write_text(json.dumps(managed))
    with pytest.raises(ValueError, match="managed"):
        stark.dispatch(["keep", ".data/app", "--dry-run"])
    assert not keep.pending().parent.exists()


def test_keep_rejects_existing_or_redirected_storage(home, checkout):
    saved = storage.PERSIST / home.relative_to("/") / ".data"
    saved.mkdir(parents=True)
    (saved / "app").write_text("previous")
    with pytest.raises(ValueError, match="persistent path"):
        stark.dispatch(["keep", ".data/app", "--dry-run"])
    saved.rename(saved.with_name("old"))
    saved.touch()
    app = next(e for e in keep.inventory(home.parent).entries if e.relative == Path(".data/app"))
    assert app.outcome == "clears"
    assert app.blocked
    saved.unlink()
    saved.symlink_to("elsewhere")
    with pytest.raises(ValueError, match="persistent path"):
        stark.dispatch(["keep", ".data/app", "--dry-run"])
    assert (saved.with_name("old") / "app").read_text() == "previous"


def test_interrupted_keep_blocks_edits_and_restore(home, checkout, pending_app):
    before = checkout.read_text()
    (home / ".data/preferences").write_text("dark")
    pid = os.fork()
    if pid == 0:
        try:
            with patch.object(keep, "apply_config", side_effect=lambda *a, **kw: os._exit(42)):
                stark.dispatch(["keep", ".data/preferences"])
        finally:
            os._exit(1)
    assert os.waitpid(pid, 0)[1] == 42 << 8
    assert checkout.read_text() == before
    assert (keep.pending() / ".data/preferences").read_text() == "dark"
    assert next(keep.pending().parent.glob("previous-*/.data/app/db")).read_text() == "original"
    for args in [
        ["keep", ".data/preferences"],
        ["keep", "--resume"],
        ["inspect", "home"],
        ["boot"],
    ]:
        with pytest.raises(ValueError, match=r"Interrupted.*recovery\.md"):
            stark.dispatch(args)


def test_rebuild_and_keep_exclude_each_other(checkout):
    def building(*args, **kwargs):
        for command in (["keep", ".data/app"], ["update"], ["build"]):
            with pytest.raises(ValueError, match="in progress"):
                stark.dispatch(command)

    with patch("subprocess.run", building):
        stark.dispatch(["build"])
    with pytest.raises(ValueError, match="in progress"):
        keep.run([".data/app"], False, stark.POLICY, False, lambda _: stark.dispatch(["switch"]))


def test_inventory_rejects_missing_stark_bind(home, checkout):
    (home / ".state/stark").rmdir()
    with pytest.raises(ValueError, match="persistent"):
        stark.dispatch(["inspect"])


def test_rejects_redirected_state(home, checkout, monkeypatch):
    keep.pending().parent.mkdir()
    keep.pending().with_name("editing").touch()
    monkeypatch.setenv("XDG_STATE_HOME", str(home / "Projects"))
    for args in (["boot"], ["inspect"], ["keep", "--resume"]):
        with pytest.raises(ValueError, match="persistent"):
            stark.dispatch(args)


def test_keep_rejects_late_save(home, checkout):
    state = proposed(home)
    state["directories"].append(".data/app")
    discard = keep.discard

    def save(original, before):
        discard(original, before)
        checkout.write_text("editor save")

    with (
        patch("subprocess.check_output", return_value=json.dumps(state)),
        patch.object(keep, "discard", save),
        pytest.raises(ValueError, match="changed"),
    ):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == "editor save"
    with pytest.raises(ValueError, match="Interrupted"):
        stark.dispatch(["boot"])


def test_keep_preserves_open_editor(home, checkout):
    state = proposed(home)
    state["directories"].append(".data/app")
    with (
        checkout.open("a") as editor,
        patch("subprocess.check_output", return_value=json.dumps(state)),
    ):
        with pytest.raises(BlockingIOError):
            stark.dispatch(["keep", ".data/app"])
        editor.write("late edit")
    assert checkout.read_text().endswith("late edit")
    assert not keep.pending().exists()


def test_keep_preserves_late_save_during_rollback(checkout):
    with ExitStack() as stack:
        editors = []

        def reject(*args, **kwargs):
            editors.append(stack.enter_context(checkout.open("a")))
            raise ValueError("rejected")

        with (
            patch("subprocess.check_output", reject),
            pytest.raises(ValueError, match="keep-persist"),
        ):
            stark.dispatch(["keep", ".data/app"])
        editors[0].write("late edit")
    assert checkout.with_name(".keep-persist.json").read_text().endswith("late edit")
    with pytest.raises(ValueError, match="Interrupted"):
        stark.dispatch(["boot"])


@pytest.mark.parametrize("symlink", [False, True])
def test_keep_preserves_concurrent_edit(home, checkout, symlink):
    original = checkout.read_text()

    def evaluate(*args, **kwargs):
        state = proposed(home)
        state["directories"].append(".data/app")
        if symlink:
            (home / "original").write_text(original)
            checkout.unlink()
            checkout.symlink_to(home / "original")
        else:
            checkout.write_text("{}")
        return json.dumps(state)

    with patch("subprocess.check_output", evaluate), pytest.raises(ValueError, match="changed"):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.is_symlink() == symlink
    assert checkout.read_text() == (original if symlink else "{}")
    assert keep.pending().with_name("editing").exists()


def test_keep_requires_backup_sync(checkout):
    before = checkout.read_text()
    run_local = subprocess.run

    def run(args, **kwargs):
        if args[0] == "sync":
            raise OSError("sync failed")
        return run_local(args, **kwargs)

    with patch("subprocess.run", run), pytest.raises(OSError, match="sync failed"):
        stark.dispatch(["keep", ".data/app"])
    assert checkout.read_text() == before
    assert not keep.pending().with_name("editing").exists()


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
    db = home / ".data/app/db"
    with db.open(), pytest.raises(ValueError, match="Close the app"):
        stark.dispatch(["keep", ".data/app"])
    for alias in (home / "alias", db.with_name("alias")):
        alias.hardlink_to(db)
        with pytest.raises(ValueError, match="hard link"):
            stark.dispatch(["keep", ".data/app"])
        alias.unlink()
    (home / ".data/app/link").symlink_to(home)
    with pytest.raises(ValueError, match="Unsupported link"):
        stark.dispatch(["keep", ".data/app"])
    (home / ".data/history").touch()
    with pytest.raises(ValueError, match="managed"):
        stark.dispatch(["keep", ".data/history"])
    assert not keep.pending().exists()


def keep_and_mount(home, *targets):
    state = proposed(home)
    paths = [str(target.relative_to(home)) for target in targets]
    for target, path in zip(targets, paths, strict=True):
        state["directories" if target.is_dir() else "files"].append(path)
    result = json.dumps(state)
    with patch("subprocess.check_output", return_value=result):
        stark.dispatch(["keep", *paths])
    (home.parent / "home-state.json").write_text(result)
    for target in targets:
        storage.mounts()[target] = storage.Mount(
            "btrfs", Path("/@saved") / target.relative_to("/"), "0:2"
        )


def test_keep_resume_checks_mount_and_conflicts(home, checkout, monkeypatch):
    target = home / ".data/app/db"
    target.chmod(0o500)
    keep_and_mount(home, target)
    assert keep.inventory(stark.POLICY).phase == "restore"
    mount = storage.mounts().pop(target)
    assert keep.inventory(stark.POLICY).phase == "unverified"
    storage.mounts()[target] = mount
    with (
        patch.object(Path, "samefile", lambda self, other: self != target),
        pytest.raises(ValueError, match="not mounted"),
    ):
        stark.dispatch(["keep", "--resume"])
    entries = {entry.relative: entry for entry in keep.inventory(home.parent).entries}
    assert entries[Path(".data/app/db")].outcome == "persistent"
    with pytest.raises(ValueError, match="managed"):
        keep.run([], False, stark.POLICY, False, baseline={".data/app/db"})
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
        table = storage.mounts().copy()
        del table[target]
        patcher.setattr(storage, "mounts", lambda: table)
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


def test_inventory_exposes_nested_pending_file(home, checkout):
    state = proposed(home)
    state["files"].append(".data/app/db")
    with patch("subprocess.check_output", return_value=json.dumps(state)):
        stark.dispatch(["keep", ".data/app/db"])
    entries = keep.inventory(home.parent).entries
    assert [entry.relative for entry in entries if entry.outcome == "clears"] == [
        Path(".data/app/db")
    ]


@pytest.mark.parametrize("stage", ["chmod", "mkdir"])
def test_resume_after_killed_restore(home, checkout, stage):
    target = home / ".data/app"
    folder = target / "nested"
    folder.mkdir()
    (folder / "secret").write_text("private")
    folder.chmod(0o500)
    target.chmod(0o500)
    keep_and_mount(home, target)
    target.chmod(0o700)
    folder.chmod(0o700)
    (folder / "secret").unlink()
    folder.rmdir()
    target.chmod(0o500)

    def kill(*_):
        os.kill(os.getpid(), signal.SIGKILL)

    pid = os.fork()
    if not pid:
        try:
            with patch(
                "shutil.copystat"
                if stage == "mkdir"
                else "modules.cli.stark.keep.restore_children",
                kill,
            ):
                stark.dispatch(["keep", "--resume"])
        finally:
            os._exit(1)
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == -signal.SIGKILL
    assert target.stat().st_mode & 0o777 == 0o700
    with pytest.raises(ValueError, match="permission change"):
        stark.dispatch(["keep", "--archive"])
    stark.dispatch(["keep", "--resume"])
    assert (folder / "secret").read_text() == "private"
    assert target.stat().st_mode & 0o777 == folder.stat().st_mode & 0o777 == 0o500


def test_link_added_at_clone_is_not_written(home, checkout):
    target = home / ".data/app/db"
    keep_and_mount(home, target)
    target.write_bytes(b"")
    lock = keep.fcntl.fcntl

    def link(fd, cmd, arg):
        if cmd == keep.fcntl.F_SETLEASE:
            (home / "alias").hardlink_to(target)
        return lock(fd, cmd, arg)

    with (
        patch("fcntl.fcntl", link),
        patch("fcntl.ioctl") as clone,
        pytest.raises(ValueError, match="overwrite"),
    ):
        stark.dispatch(["keep", "--resume"])
    clone.assert_not_called()
    assert not (home / "alias").read_bytes()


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
        patch("fcntl.ioctl", side_effect=OSError(errno.EOPNOTSUPP, "no clone")),
        patch("shutil.copyfileobj", side_effect=interrupt),
        pytest.raises(OSError, match="interrupted"),
    ):
        stark.dispatch(["keep", "--resume"])
    assert not list(missing.parent.iterdir())
    assert target.stat().st_mode & 0o777 == 0o500
    assert missing.parent.stat().st_mode & 0o777 == 0o500
    with (
        patch("fcntl.ioctl", side_effect=OSError(errno.EIO, "disk error")),
        pytest.raises(OSError, match="disk error"),
    ):
        stark.dispatch(["keep", "--resume"])
    assert not missing.exists()
    with patch("fcntl.ioctl", side_effect=OSError(errno.EXDEV, "different filesystem")):
        stark.dispatch(["keep", "--resume"])
    assert missing.read_text() == "recover me"
    assert missing.stat().st_mode & 0o777 == 0o600
    assert target.stat().st_mode & 0o777 == 0o500
    assert missing.parent.stat().st_mode & 0o777 == 0o500
    assert (target / "db").stat().st_ino == inode


@pytest.mark.parametrize(
    "change,error",
    [("unmount", "not mounted"), ("edit", "verification failed"), ("open", "Close the app")],
)
def test_restore_rechecks_all_targets(home, checkout, monkeypatch, change, error):
    first = home / ".data/settings"
    first.write_text("before")
    target = home / ".data/app"
    keep_and_mount(home, first, target)
    (target / "db").unlink()
    restore = keep.restore_missing

    def interrupt(src, dest):
        restore(src, dest)
        if change == "unmount":
            storage.mounts().pop(target)
        else:
            first.write_text("late save")

    monkeypatch.setattr(keep, "restore_missing", interrupt)

    def review(_):
        if change == "open":
            stack.enter_context(first.open())

    with ExitStack() as stack, pytest.raises(ValueError, match=error):
        keep.run([], False, stark.POLICY, False, review=review)
    if change == "open":
        assert not (target / "db").exists()
    assert keep.pending().is_dir()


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


def test_stale_tracks_active_policy(home, monkeypatch, capsys):
    policy = home.parent
    root = policy / "persist"
    monkeypatch.setattr(storage, "PERSIST", root)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    manifest = policy / "system-state.json"
    for name in (
        "etc/login",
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
