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


def test_failed_update_check_stops_without_activation(pins, tmp_path, monkeypatch):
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
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setattr("sys.argv", ["stark", "update", "desktop", "--exclude", "editor"])
    for name, script in {
        "nix": """
            if [ "$1" = flake ] && [ "$2" = check ]; then exit 7; fi
            if [ "$1" != develop ] || [ "$2" != -c ]; then exit 2; fi
            shift 2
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
    assert pins.read_text() == "updated\n"
    assert not Path("activated").exists()
