import subprocess
from pathlib import Path

import pytest

from modules.cli.stark import stark


@pytest.mark.parametrize("args", [["--", "--accept"], ["--exclude=-a"]])
def test_update_rejects_option_like_names(checkout, args):
    with pytest.raises(ValueError, match="cannot start with"):
        stark.dispatch(["update", *args])


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    local = subprocess.check_output(["git", "rev-parse", "--local-env-vars"], text=True)
    for name in [*local.split(), "TACK_DIR"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    checkout = tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", checkout], check=True)
    monkeypatch.setenv("NH_OS_FLAKE", str(checkout))
    monkeypatch.setattr(stark, "POLICY", tmp_path)
    monkeypatch.setattr(stark, "PROFILE", tmp_path / "system")
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    return checkout


def test_unset_checkout_does_not_select_current_repository(checkout, monkeypatch):
    monkeypatch.chdir(checkout)
    monkeypatch.delenv("NH_OS_FLAKE")
    with pytest.raises(ValueError, match="NH_OS_FLAKE"):
        stark.dispatch(["update"])


def test_update_preserves_dirty_pins(checkout, monkeypatch):
    monkeypatch.setenv("GIT_DIR", "/missing")
    pins = checkout / ".tack/pins.toml"
    pins.parent.mkdir()
    pins.write_text("local edits")
    with pytest.raises(ValueError, match="Commit or stash"):
        stark.dispatch(["update"])
    assert pins.read_text() == "local edits"


def stub(name, script=""):
    path = Path.cwd() / name
    path.write_text(f'#!/bin/sh\nprintf "%s\\n" "$PWD" "$@" >> "$0.log"\n{script}\n')
    path.chmod(0o700)
    return path.with_suffix(".log")


@pytest.mark.parametrize("mode", ["build", "test", "boot", "switch"])
def test_rebuild_uses_checkout(checkout, monkeypatch, mode):
    nh_log = stub("nh")
    monkeypatch.setenv("GIT_DIR", "/missing")
    stark.dispatch([mode])
    cwd, command, action, *args = nh_log.read_text().splitlines()
    assert (cwd, command, action) == (str(checkout), "os", mode)
    assert args[-1] == "."


def test_build_propagates_failure(checkout, monkeypatch):
    stub("nh", "exit 9")
    monkeypatch.setattr("sys.argv", ["stark", "build"])
    with pytest.raises(SystemExit) as error:
        stark.main()
    assert error.value.code == 9


@pytest.mark.parametrize("metadata", [None, "pointer", "symlink"])
def test_rejects_non_checkout(checkout, monkeypatch, metadata):
    nested = checkout / "nested"
    nested.mkdir()
    if metadata == "symlink":
        (nested / ".git").symlink_to(checkout / ".git")
    elif metadata == "pointer":
        (nested / ".git").write_text(f"gitdir: {checkout}/.git\n")
    monkeypatch.setenv("NH_OS_FLAKE", str(nested))
    with pytest.raises(ValueError, match="Expected a Git checkout"):
        stark.dispatch(["update"])


@pytest.mark.parametrize("failure", [None, "shell", "flake"])
def test_update_checks_without_activation(checkout, monkeypatch, failure):
    pins = checkout / ".tack/pins.toml"
    pins.parent.mkdir()
    pins.touch()
    git = ["git", "-C", checkout, "-c", "user.name=Test", "-c", "user.email=test@example.org"]
    subprocess.run([*git, "add", ".tack"], check=True)
    subprocess.run([*git, "commit", "-qm", "pins"], check=True)
    monkeypatch.setattr("sys.argv", ["stark", "update", "desktop", "--exclude", "editor"])
    nh_log = stub("nh")
    nix_log = stub(
        "nix",
        f"""
        if [ "$1" = "{failure}" ]; then exit 7; fi
        if [ "$1" = shell ]; then echo updated > .tack/pins.toml; fi
        """,
    )
    if failure:
        with pytest.raises(SystemExit) as error:
            stark.main()
        assert error.value.code == 7
    else:
        stark.main()
    args = nix_log.read_text().splitlines()
    assert args[0] == str(checkout)
    assert "desktop" in args
    assert "--exclude=editor" in args
    if failure != "shell":
        assert pins.read_text() == "updated\n"
        assert "check" in args
    else:
        assert "check" not in args
    assert not nh_log.exists()
