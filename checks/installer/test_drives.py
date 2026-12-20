import json
import subprocess
from pathlib import Path

import pytest

from checks.installer.fixtures import disk_usage


@pytest.mark.parametrize(
    "child,mount", [("part", "/checkout"), ("part", "[SWAP]"), ("crypt", None)]
)
def test_busy_drive_is_ineligible(installer, probe_output, child, mount):
    installer.block_devices = lambda *_: [{"type": "disk", "size": 1}]
    probe_output.return_value = disk_usage(child=child, mount=mount)
    with pytest.raises(ValueError, match="mounts, active swap or dependent devices"):
        installer.check_target(Path("/dev/mock"))


@pytest.mark.parametrize(
    "usage", [disk_usage(disk_fs="LVM2_member"), disk_usage(part_fs="zfs_member")]
)
def test_shared_storage_is_ineligible(installer, probe_output, usage):
    installer.block_devices = lambda *_: [{"type": "disk", "size": 1}]
    probe_output.side_effect = [usage, '{"signatures": []}']
    with pytest.raises(ValueError, match="LVM or ZFS member"):
        installer.check_target(Path("/dev/mock"))


@pytest.mark.parametrize("path", ["/dev/mock", "/dev/mock1"])
@pytest.mark.parametrize("signature", ["LVM2_member", "zfs_member"])
def test_signature_hidden_from_lsblk_blocks_install(installer, probe_output, path, signature):
    def probe(*args):
        if "lsblk" in args:
            return disk_usage()
        return json.dumps({"signatures": [{"type": signature}] if path in args else []})

    probe_output.side_effect = probe
    with pytest.raises(ValueError, match="LVM or ZFS member"):
        installer.check_disk_usage(Path("/dev/mock"))


def test_signature_probe_fails_closed(installer, probe_output):
    installer.block_devices = lambda *_: [{"type": "disk", "size": 1}]
    probe_output.side_effect = [disk_usage(), subprocess.CalledProcessError(1, "wipefs")]
    with pytest.raises(subprocess.CalledProcessError):
        installer.check_target(Path("/dev/mock"))


@pytest.mark.parametrize("answer", ["0", "2", "010"])
def test_invalid_selection_never_picks_the_only_drive(installer, monkeypatch, answer):
    installer.disk_aliases = lambda: {Path("/dev/a"): Path("/by-id/ssd")}
    installer.block_devices = lambda *_: [{"name": "/dev/a", "type": "disk"}]
    installer.check_target = lambda _: {"size": 1, "model": "SSD", "serial": "123"}
    monkeypatch.setattr("builtins.input", lambda _: answer)
    with pytest.raises(ValueError, match="Invalid drive selection"):
        installer.choose_disk()


def test_disk_discovery_reports_each_rejected_drive(installer, capsys):
    aliases = {Path("/dev/a"): Path("/by-id/busy"), Path("/dev/b"): Path("/by-id/failed")}
    installer.disk_aliases = lambda: aliases
    installer.block_devices = lambda *_: [
        {"name": "/dev/a", "type": "disk"},
        {"name": "/dev/b", "type": "disk"},
        {"name": "/dev/c", "type": "disk"},
        {"name": "/dev/c1", "type": "part"},
    ]

    def reject(disk):
        if disk == Path("/by-id/busy"):
            raise ValueError("Active swap")
        if disk == Path("/by-id/failed"):
            raise subprocess.CalledProcessError(1, ["sudo", "wipefs"])
        pytest.fail(f"Unexpected drive: {disk}")

    installer.check_target = reject
    with pytest.raises(ValueError, match="No eligible whole drives"):
        installer.choose_disk()
    errors = capsys.readouterr().err
    assert "/by-id/busy: Active swap" in errors
    assert "/by-id/failed: wipefs" in errors
    assert "/dev/c: no persistent ID" in errors


def test_lvm_discovery_requires_a_successful_report_without_pool(
    installer, monkeypatch, probe_output
):
    monkeypatch.setattr(installer.os.path, "lexists", lambda _: False)
    groups = [{"vg_name": "other-pool"}]
    probe_output.return_value = json.dumps({"report": [{"vg": groups}]})
    installer.check_fresh_names()

    groups.append({"vg_name": "pool"})
    probe_output.return_value = json.dumps({"report": [{"vg": groups}]})
    with pytest.raises(ValueError, match="volume group pool"):
        installer.check_fresh_names()
    probe_output.side_effect = subprocess.CalledProcessError(5, "vgs")
    with pytest.raises(subprocess.CalledProcessError):
        installer.check_fresh_names()


@pytest.mark.parametrize(
    "report",
    [
        "",
        "{}",
        '{"report": [{}]}',
        '{"report": [{"vg": {}}]}',
        '{"report":[{"vg":[{"vg_name":null}]}]}',
    ],
)
def test_invalid_lvm_report_blocks_install(installer, monkeypatch, probe_output, report):
    monkeypatch.setattr(installer.os.path, "lexists", lambda _: False)
    probe_output.return_value = report
    with pytest.raises(ValueError, match="LVM report"):
        installer.check_fresh_names()
