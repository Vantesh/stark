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
    assert len(text.splitlines()) <= 128 and "event 149" in text
    assert "Out of space" in text and "seed.py (exit 1)" in text
    captured = capsys.readouterr()
    assert "private-value" not in text + captured.out + captured.err


def test_progress_ignores_malformed_nix_events(installer, monkeypatch):
    ui = installer.ui
    monkeypatch.setattr(ui, "progress", "")
    activities = {}
    ui.nix_progress(b'@nix {"action":"start","type":104,"id":42}', activities)
    ui.nix_progress(b'@nix {"action":"result","type":105,"id":42,"fields":[3,8,1,0]}', activities)
    ui.nix_progress(b"@nix truncated", activities)
    assert ui.progress.strip() == "builds 3/8"
