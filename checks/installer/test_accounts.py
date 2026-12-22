import subprocess
from unittest.mock import Mock

import pytest

from installer import seed

HASH = "$y$j9T$salt$fixture"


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


@pytest.fixture
def chpasswd(tmp_path, monkeypatch):
    (tmp_path / "etc").mkdir()
    shadow = tmp_path / "etc/shadow"
    shadow.write_text("root:!:::::::\nalice:!:::::::\n")
    shadow.chmod(0o600)
    run = Mock()
    monkeypatch.setattr(subprocess, "run", run)
    return run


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


def test_only_login_receives_password_on_stdin(tmp_path, chpasswd):
    seed.set_login_password(tmp_path, "alice", HASH)
    chpasswd.assert_called_once_with(
        ["chroot", tmp_path, "/nix/var/nix/profiles/system/sw/bin/chpasswd", "-e"],
        input=f"alice:{HASH}\n",
        text=True,
        check=True,
    )


@pytest.mark.parametrize("name,hashed", [("root", HASH), ("alice", HASH + "\nroot:" + HASH)])
def test_seed_rejects_root_writes(tmp_path, chpasswd, name, hashed):
    with pytest.raises(ValueError, match="Invalid"):
        seed.set_login_password(tmp_path, name, hashed)
    chpasswd.assert_not_called()


@pytest.mark.parametrize("name", ["root", "alice"])
def test_seed_requires_fresh_accounts(tmp_path, chpasswd, name):
    shadow = tmp_path / "etc/shadow"
    shadow.write_text(shadow.read_text().replace(f"{name}:!", f"{name}:"))
    with pytest.raises(SystemExit, match=name):
        seed.set_login_password(tmp_path, "alice", HASH)
    chpasswd.assert_not_called()


def test_shadow_rejects_insecure_permissions(tmp_path, chpasswd):
    (tmp_path / "etc/shadow").chmod(0o644)
    with pytest.raises(SystemExit, match="permissions"):
        seed.set_login_password(tmp_path, "alice", HASH)
    chpasswd.assert_not_called()


def test_persisted_identity_must_pass_boot_checks(tmp_path, monkeypatch):
    def validate():
        seed.validate_identity(tmp_path, "alice", HASH)

    names = seed.STATE["requiredMutable"] + seed.STATE["requiredPersistent"]
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("data")
    required = tmp_path / ".required"
    manifest = "\n".join(names) + "\n"
    required.write_text(manifest.rstrip("\n"))
    with pytest.raises(SystemExit, match="Truncated"):
        validate()
    required.write_text(manifest)
    shadow = tmp_path / "etc/shadow"
    shadow.chmod(0o644)
    with pytest.raises(SystemExit, match="permissions"):
        validate()
    shadow.chmod(0o600)
    with monkeypatch.context() as m:
        m.setattr(seed.os, "geteuid", lambda: shadow.stat().st_uid + 1)
        with pytest.raises(SystemExit, match="owner"):
            validate()
    with pytest.raises(SystemExit, match="Invalid shadow entry"):
        validate()
    shadow.write_text("root:!:::::::\nalice:!:::::::\n")
    with pytest.raises(SystemExit, match="alice"):
        validate()
    shadow.write_text(f"root:{HASH}:::::::\nalice:{HASH}:::::::\n")
    with pytest.raises(SystemExit, match="root"):
        validate()
    shadow.write_text(f"root:!:::::::\nalice:{HASH}:::::::\n")
    with pytest.raises(SystemExit, match="machine ID"):
        validate()
    (tmp_path / "etc/machine-id").write_text("a" * 32 + "\n")
    validate()
    required.write_text(manifest.replace("etc/shadow\n", ""))
    with pytest.raises(SystemExit, match=r"Invalid \.required"):
        validate()
    required.write_text(manifest)
    shadow.unlink()
    shadow.symlink_to("passwd")
    with pytest.raises(SystemExit, match="unsafe etc/shadow"):
        validate()
