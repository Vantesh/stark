import subprocess
from pathlib import Path

import pytest

from modules.apps.stark import stark


def test_update_preserves_dirty_pins(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NH_OS_FLAKE", str(tmp_path))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / ".git"))
    subprocess.run(["git", "init", "-q"], check=True)
    Path(".tack").mkdir()
    pins = Path(".tack/pins.toml")
    pins.write_text("local edits")
    with pytest.raises(SystemExit, match=".tack"):
        stark.update_pins([], [])
    assert pins.read_text() == "local edits"


def test_failed_update_check_stops_without_activation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stark, "enter_checkout", lambda: None)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["stark", "update"])
    for name, script in {
        "git": 'if [ "$1" = status ] && [ -f updated ]; then echo modified; fi',
        "nix": 'if [ "$1 $2" = "flake check" ]; then exit 7; fi; : > updated',
        "nh": ": > activated",
    }.items():
        Path(name).write_text(f"#!/bin/sh\n{script}\n")
        Path(name).chmod(0o700)
    with pytest.raises(SystemExit) as error:
        stark.main()
    assert error.value.code == 7
    assert Path("updated").exists()
    assert not Path("activated").exists()
