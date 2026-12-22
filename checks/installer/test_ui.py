import subprocess
import sys

import pytest


def test_command_output_is_live_and_failures_hide_arguments(installer, capfd):
    with pytest.raises(subprocess.CalledProcessError) as failure:
        installer.ui.run(
            sys.executable,
            "-c",
            "import sys; print('building'); sys.exit('no space left')",
            "private-value",
        )
    out, err = capfd.readouterr()
    assert "building" in out
    assert "no space left" in err
    installer.ui.failure(failure.value)
    output, error = capfd.readouterr()
    assert "exit 1" in error
    assert "private-value" not in out + err + output + error


def test_select_host(installer, monkeypatch):
    hosts = ["atlas", "jarvis"]
    answers = iter(["2", "n", "friday", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    created = []
    installer.create_host = created.append
    assert installer.choose_host(hosts) == "jarvis"
    assert installer.choose_host(hosts) == "friday"
    assert created == ["friday"]
    with pytest.raises(ValueError, match="Invalid host"):
        installer.choose_host(hosts)


def test_drive_summary_escapes_control_characters(installer, capsys):
    installer.ui.fields(Model="SSD\nSerial  fake", Serial="demo\x1b[2J")
    model, serial = capsys.readouterr().out.splitlines()
    assert r"SSD\nSerial  fake" in model
    assert r"demo\x1b[2J" in serial
