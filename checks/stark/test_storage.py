import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.apps.stark import data, stark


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
