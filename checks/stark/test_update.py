import subprocess
from pathlib import Path

import pytest

from cli import stark


@pytest.mark.parametrize("args", [["--", "--accept"], ["--exclude=-a"]])
def test_update_rejects_option_like_names(args, monkeypatch):
    monkeypatch.setattr("sys.argv", ["stark", "update", *args])
    with pytest.raises(SystemExit, match="cannot start with"):
        stark.main()


@pytest.fixture
def pins(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NH_OS_FLAKE", raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    subprocess.run(["git", "init", "-q"], check=True)
    Path(".tack").mkdir()
    return tmp_path / ".tack/pins.toml"


@pytest.mark.parametrize("checkout", [".", "alias", ""])
def test_update_preserves_dirty_pins(pins, monkeypatch, checkout):
    Path("alias").symlink_to(Path.cwd())
    monkeypatch.setenv("NH_OS_FLAKE", checkout)
    monkeypatch.setenv("GIT_DIR", "/missing")
    monkeypatch.setattr("sys.argv", ["stark", "update"])
    pins.write_text("local edits")
    with pytest.raises(SystemExit, match="Commit or stash"):
        stark.main()
    assert pins.read_text() == "local edits"


@pytest.fixture
def worktree(pins, tmp_path):
    pins.touch()
    subprocess.run(["git", "add", pins], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "pins",
        ],
        check=True,
    )
    linked = tmp_path / "linked"
    subprocess.run(["git", "worktree", "add", "-q", "--detach", linked], check=True)
    return linked


def test_build_uses_linked_checkout(worktree, tmp_path, monkeypatch, capfd):
    nh = tmp_path / "nh"
    nh.write_text("#!/bin/sh\npwd\n")
    nh.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setenv("NH_OS_FLAKE", str(worktree))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / ".git"))
    monkeypatch.setattr("sys.argv", ["stark", "build"])
    stark.main()
    assert capfd.readouterr().out.strip() == str(worktree)


@pytest.mark.parametrize("metadata", [None, "invalid", "copied"])
def test_rejects_non_checkout(worktree, monkeypatch, metadata):
    nested = worktree / "nested"
    nested.mkdir()
    if metadata:
        pointer = (worktree / ".git").read_text() if metadata == "copied" else metadata
        (nested / ".git").write_text(pointer)
    monkeypatch.setenv("NH_OS_FLAKE", str(nested))
    with pytest.raises(SystemExit, match="Expected a Git checkout"):
        stark.enter_checkout()


def test_failed_update_check_stops_without_activation(worktree, tmp_path, monkeypatch):
    monkeypatch.setenv("NH_OS_FLAKE", str(worktree))
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setattr("sys.argv", ["stark", "update", "desktop", "--exclude", "editor"])
    for name, script in {
        "nix": """
            if [ "$1" = flake ] && [ "$2" = check ]; then exit 7; fi
            if [ "$1 $2 $3" != "shell -f ./.tack" ] || [ "$5" != -c ]; then exit 2; fi
            shift 5
            exec "$@"
        """,
        "tack": """
            printf '%s\\n' "$@" > arguments
            echo updated > .tack/pins.toml
        """,
        "nh": ": > activated",
    }.items():
        Path(name).write_text(f"#!/bin/sh\n{script}\n")
        Path(name).chmod(0o700)
    with pytest.raises(SystemExit) as error:
        stark.main()
    assert error.value.code == 7
    assert Path("arguments").read_text().splitlines() == ["update", "--exclude=editor", "desktop"]
    assert (worktree / ".tack/pins.toml").read_text() == "updated\n"
    assert (tmp_path / ".tack/pins.toml").read_text() == ""
    assert not Path("activated").exists()
