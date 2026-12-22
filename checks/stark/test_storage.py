import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.apps.stark import stark


@pytest.mark.parametrize("view", ["root", "stale", "home", "persist"])
def test_inspect_requires_storage_before_sudo(tmp_path, monkeypatch, view):
    monkeypatch.setattr(stark, "POLICY", tmp_path)
    monkeypatch.setattr("sys.argv", ["stark", "inspect", view])
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with (
        patch("os.execv") as sudo,
        patch("subprocess.check_output") as scan,
        pytest.raises(SystemExit, match=r"profiles\.storage"),
    ):
        stark.main()
    sudo.assert_not_called()
    scan.assert_not_called()


@pytest.fixture
def policy(tmp_path, monkeypatch):
    monkeypatch.setattr(stark, "POLICY", tmp_path)
    boot = {
        "mounts": {"/home": "@home"},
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
    (tmp_path / "boot-state.json").write_text(json.dumps(boot))
    return tmp_path


@pytest.mark.usefixtures("policy")
@pytest.mark.parametrize(
    ("args", "expected"),
    [([], ["/etc/new file"]), (["--include-saved"], ["/etc/new file", "/etc/passwd"])],
)
def test_storage_excludes_file_mounts(args, expected, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["stark", "inspect", "root", *args])
    dev = Path("/").stat().st_dev
    files = f"{dev} /etc/passwd\0{dev} /etc/new file\0{dev + 1} /etc/machine-id\0"
    with patch("subprocess.check_output", side_effect=[b"tmpfs\n", files.encode()]) as output:
        stark.main()
    mount, scan = output.call_args_list
    assert Path(mount.args[0][0]) == Path("/run/current-system/sw/bin/findmnt")
    assert scan.args[0][:2] == ["/run/wrappers/bin/sudo", Path("/run/current-system/sw/bin/find")]
    assert capsys.readouterr().out.splitlines() == expected


@pytest.mark.usefixtures("policy")
def test_storage_refuses_disk_root_before_scanning():
    with (
        patch("subprocess.check_output", return_value=b"btrfs\n") as output,
        pytest.raises(SystemExit, match="tmpfs"),
    ):
        stark.inspect_root(False)
    assert output.call_count == 1


@pytest.fixture
def home(policy, monkeypatch):
    path = policy / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    user = {
        "home": str(path),
        "directories": [{"directory": ".config/editor"}],
        "files": [{"file": ".data/history"}],
    }
    preview = {
        "roots": [".config", ".data", ".state"],
        "generated": [".config/editor/settings", ".config/editor/local", ".config/link/file"],
    }
    (policy / "home-state.json").write_text(json.dumps({"users": {"alice": user}}))
    (policy / "home-preview.json").write_text(json.dumps(preview))
    return path


def test_home_preview(home, monkeypatch, capsys):
    for name in (".config/editor", ".state/logs", ".cache", "Downloads", ".data"):
        (home / name).mkdir(parents=True)
    (home / ".config/editor/settings").symlink_to("/nix/store/generated")
    (home / ".config/link").symlink_to(home.parent)
    (home / ".config/disabled").mkdir()
    for name in ("note", ".config/editor/local", ".state/logs/latest", ".data/history"):
        (home / name).write_text("private")
    monkeypatch.setattr("sys.argv", ["stark", "inspect", "home"])
    stark.main()
    assert set(capsys.readouterr().out.splitlines()) == {
        "durable\t.config/editor",
        "durable\t.config/editor/local",
        "durable\t.data/history",
        "generated\t.config/editor/settings",
        "link\t.config/link",
        "cache\t.cache",
        "disposable\t.state/logs",
        "disposable\t.config/disabled",
        "personal\tDownloads",
        "personal\tnote",
    }
    assert (home / ".state/logs/latest").read_text() == "private"


def test_home_reports_inaccessible_branch(home, monkeypatch, capsys):
    (home / ".config").mkdir()
    (home / "note").touch()
    original = os.open

    def deny_config(name, *args, **kwargs):
        if name == ".config":
            raise PermissionError
        return original(name, *args, **kwargs)

    monkeypatch.setattr(os, "open", deny_config)
    stark.inspect_home()
    assert capsys.readouterr().out.splitlines() == ["unreadable\t.config", "personal\tnote"]


def test_persistence_includes_boot_and_home_files(home, capsys):
    (home.parent / "persistence.json").write_text('{"/var/lib/app":"0700"}')
    stark.inspect_persistence()
    assert {
        "@home\t/home",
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
    monkeypatch.setattr(stark, "PERSIST", root)
    monkeypatch.setattr("sys.argv", ["stark", "inspect", "stale"])
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    boot = policy / "boot-state.json"
    services = policy / "persistence.json"
    for name in (
        ".lock",
        ".required",
        "installation.json",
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
    (saved / ".config/editor").mkdir(parents=True)
    (saved / ".config/editor/private").touch()
    (saved / ".data").mkdir()
    (saved / ".data/history").touch()
    (root / "link").symlink_to(home)
    with patch("subprocess.check_output", return_value=b"btrfs /@persist\n") as output:
        services.write_text('{"/var/lib/app":"0700"}')
        stark.main()
        assert capsys.readouterr().out.splitlines() == [
            "etc/ssh/old",
            "etc/unknown",
            "link",
            "var/lib/old",
            "Unclaimed paths: 4",
        ]
        assert Path(output.call_args.args[0][0]) == Path("/run/current-system/sw/bin/findmnt")
        services.write_text('{"/var/lib/app":"0700","/var/lib/old":"0700"}')
        stark.main()
        assert capsys.readouterr().out.splitlines() == [
            "etc/ssh/old",
            "etc/unknown",
            "link",
            "Unclaimed paths: 3",
        ]
        boot.unlink()
        with pytest.raises(SystemExit, match=r"boot-state\.json"):
            stark.main()
        assert not capsys.readouterr().out
    assert (root / "var/lib/old/data").exists()


def test_stale_refuses_symlinked_parent(tmp_path):
    (tmp_path / "home").symlink_to(tmp_path)
    with pytest.raises(NotADirectoryError):
        list(stark.unclaimed_paths(tmp_path, {Path("home/alice")}))
