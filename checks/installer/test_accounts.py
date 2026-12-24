import io
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from installer import seed

HASH = "$y$j9T$" + "a" * 22 + "$" + "b" * 43


@pytest.fixture
def target(tmp_path, monkeypatch):
    (tmp_path / ".snapshots").mkdir()
    (tmp_path / "etc").mkdir()
    home = tmp_path / "persist/home/alice"
    (home / "Projects/stark").mkdir(parents=True)
    monkeypatch.setattr(seed, "check_home", Mock(return_value=home))
    monkeypatch.setattr(seed.sys, "stdin", io.StringIO(HASH))
    monkeypatch.setattr(seed.os, "chown", Mock())
    return tmp_path


@pytest.mark.parametrize("networkmanager", [False, True])
def test_seed_with_or_without_networkmanager(target, networkmanager):
    etc = target / "persist/etc"
    connections = etc / "NetworkManager/system-connections"
    if networkmanager:
        connections.mkdir(parents=True)
        (connections / "profile").write_text("keep")
        etc.chmod(0o755)
    seed.seed(target, "alice", Path("Projects/stark"), [])
    if networkmanager:
        assert (connections / "profile").read_text() == "keep"
    assert etc.stat().st_mode & 0o7777 == 0o700
    assert (etc / "login").read_text() == HASH + "\n"
    assert (etc / "machine-id").stat().st_size == 33


@pytest.mark.parametrize("path", ["persist/etc", "etc/machine-id"])
def test_seed_rejects_symlinks(target, path):
    outside = target / "outside"
    outside.mkdir()
    outside.chmod(0o755)
    (target / path).symlink_to(outside)
    with pytest.raises(SystemExit, match=path):
        seed.seed(target, "alice", Path("Projects/stark"), [])
    assert outside.stat().st_mode & 0o7777 == 0o755
    assert not any(outside.iterdir())


@pytest.mark.parametrize("name", ["machine-id", "login"])
def test_seed_never_replaces_identity(target, name):
    existing = target / "persist/etc" / name
    existing.parent.mkdir()
    existing.write_text("keep")
    with pytest.raises(FileExistsError, match=f"persist/etc/{name}"):
        seed.seed(target, "alice", Path("Projects/stark"), [])
    assert existing.read_text() == "keep"


def test_state_seed_copies_only_identity_without_overwriting(tmp_path):
    persist = tmp_path / "persist"
    directory = "var/lib/nixos"
    uid_map = "var/lib/nixos/uid-map"
    (tmp_path / directory).mkdir(parents=True)
    (tmp_path / uid_map).write_text("alice")
    (persist / directory).mkdir(parents=True)
    (tmp_path / directory / "other").touch()
    seed.copy_state(tmp_path, persist, [uid_map])
    assert not (persist / directory / "other").exists()
    (tmp_path / uid_map).write_text("other")
    with pytest.raises(SystemExit, match="Collision"):
        seed.copy_state(tmp_path, persist, [uid_map])
    assert (persist / uid_map).read_text() == "alice"
    (persist / uid_map).unlink()
    (persist / uid_map).symlink_to(tmp_path / "outside")
    with pytest.raises(SystemExit, match="Unsafe destination"):
        seed.copy_state(tmp_path, persist, [uid_map])


def test_login_name_length_limit():
    assert seed.login_name("a" * 31) == "a" * 31
    with pytest.raises(ValueError, match="Invalid login name"):
        seed.login_name("a" * 32)


def test_only_confirmed_login_password_reaches_mkpasswd(installer, monkeypatch, capsys):
    valid = "é" * 255 + "a"
    too_long = "é" * 256
    prompt = Mock(side_effect=["", "", too_long, too_long, "one", "two", valid, valid])
    monkeypatch.setattr(installer.getpass, "getpass", prompt)
    hash_password = Mock(return_value=HASH)
    monkeypatch.setattr(subprocess, "check_output", hash_password)
    assert installer.prompt_password("alice") == HASH
    hash_password.assert_called_once()
    assert hash_password.call_args.kwargs["input"] == valid + "\n"
    assert valid not in str(hash_password.call_args.args)
    out, err = capsys.readouterr()
    assert all(value not in out + err for value in ("one", "two", "é", HASH, "root"))


def test_seed_rejects_additional_credentials():
    with pytest.raises(ValueError, match="Invalid login name"):
        seed.login_name("root")
    with pytest.raises(ValueError, match="Invalid password hash"):
        seed.login_hash(HASH + "\nroot:" + HASH)
    with pytest.raises(ValueError, match="Invalid password hash"):
        seed.login_hash(HASH[:-1])
