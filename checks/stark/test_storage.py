from pathlib import Path
from unittest.mock import patch

import pytest

from modules.apps.stark import stark


@pytest.mark.parametrize(
    ("args", "expected"),
    [([], ["/etc/new file"]), (["--all"], ["/etc/new file", "/etc/passwd"])],
)
def test_storage_excludes_file_mounts(args, expected, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["stark", "storage", *args])
    dev = Path("/").stat().st_dev
    files = f"{dev} 12 /etc/passwd\0{dev} 8 /etc/new file\0{dev + 1} 32 /etc/machine-id\0"
    with patch("subprocess.check_output", side_effect=[b"tmpfs\n", files.encode()]):
        stark.main()
    assert capsys.readouterr().out.splitlines() == expected


def test_storage_refuses_disk_root_before_scanning():
    with (
        patch("subprocess.check_output", return_value=b"btrfs\n") as output,
        pytest.raises(SystemExit, match="tmpfs"),
    ):
        stark.storage(False)
    assert output.call_count == 1
