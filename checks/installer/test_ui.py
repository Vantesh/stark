import subprocess
import sys

import pytest


def test_failure_logs_exclude_command_secrets(installer, monkeypatch, tmp_path, capsys):
    ui = installer.ui
    monkeypatch.setattr(ui, "verbose", True)
    monkeypatch.setattr(ui.tempfile, "tempdir", str(tmp_path))
    for i in range(150):
        ui.note(f"event {i}")
    script = tmp_path / "seed.py"
    script.write_text("import sys\nsys.exit('No space left: token=' + sys.argv[1])\n")
    with pytest.raises(subprocess.CalledProcessError) as failure:
        ui.run(sys.executable, script, "private-value")
    ui.failure(failure.value)
    log = next(tmp_path.glob("*/install.log"))
    text = log.read_text()
    assert log.stat().st_mode & 0o777 == 0o600
    assert len(text.splitlines()) <= 128
    assert "event 149" in text
    assert "Out of space" in text
    assert "seed.py (exit 1)" in text
    captured = capsys.readouterr()
    assert "private-value" not in text + captured.out + captured.err


def test_drive_summary_escapes_control_characters(installer, capsys):
    installer.ui.fields(Model="SSD\nSerial  fake", Serial="demo\x1b[2J")
    assert capsys.readouterr().out.splitlines() == [
        r"  Model   SSD\nSerial  fake",
        r"  Serial  demo\x1b[2J",
    ]
