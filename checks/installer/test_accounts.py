import subprocess
from unittest.mock import Mock

import pytest

from installer import seed

HASH = "$y$j9T$" + "a" * 22 + "$" + "b" * 43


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
