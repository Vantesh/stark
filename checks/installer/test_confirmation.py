from unittest.mock import Mock

import pytest

from checks.installer.fixtures import SCRIPT, disk_usage

SIGNATURES = '{"signatures": []}'
PARTITIONS = '{"blockdevices": []}'
CONFLICT = '{"blockdevices": [{"path": "/dev/b2", "partlabel": "atlas-luks", "pkname": "/dev/b"}]}'


@pytest.fixture
def confirm(installer, tmp_path, monkeypatch, probe_output):
    disk = tmp_path / "disk"
    identity = {
        "type": "disk",
        "size": 84 * installer.GIB,
        "maj:min": "1:0",
        "disk-seq": 1,
        "model": "Example SSD",
        "serial": "SN123",
    }
    plan = {
        "target": str(disk),
        "script": SCRIPT,
        "manifest": '{"/var/lib/nixos": "0755"}',
        "prepare": "disko.drv^out",
        "derivation": "system.drv",
        "sizesGiB": {"swap": 32, "esp": 5, "minimum": 84},
        "labels": {"luks": "atlas-luks"},
    }
    installer.block_devices = Mock(return_value=[identity.copy()])
    probe_output.side_effect = [disk_usage(), SIGNATURES, PARTITIONS] * 2
    installer.run = Mock()
    installer.check_fresh_names = lambda: None
    installer.check_install_prerequisites = lambda: None
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("Asked to erase an unsafe drive"))

    def confirm(**changes):
        installer.confirm_target(
            "atlas", disk, identity, plan | changes, tmp_path, "", tmp_path / "out"
        )

    return confirm


@pytest.mark.parametrize(
    "changes,message",
    [
        ({"target": "/dev/other"}, "Target changed"),
        ({"sizesGiB": {"swap": 32, "esp": 5, "minimum": 37}}, "Invalid install plan sizes"),
        ({"script": "/missing/disko"}, "Missing executable Disko script"),
        ({"manifest": "{}"}, "Missing persistence directories"),
        ({"manifest": '{"/srv": "0788"}'}, "Invalid directory mode"),
        ({"manifest": '{"/../srv": "0755"}'}, "Invalid relative directory"),
    ],
)
def test_invalid_plan_rejected_before_confirmation(confirm, changes, message):
    with pytest.raises(ValueError, match=message):
        confirm(**changes)


def test_disk_rejects_size_one_byte_below_minimum(installer, confirm):
    installer.block_devices.return_value[0]["size"] -= 1
    with pytest.raises(ValueError, match="at least 84 GiB"):
        confirm()


def test_conflicting_label_prevents_confirmation(confirm, probe_output):
    probe_output.side_effect = [disk_usage(), SIGNATURES, CONFLICT]
    with pytest.raises(ValueError, match="atlas-luks"):
        confirm()


def test_lowercase_erase_cancels_at_minimum_size(installer, confirm, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "erase")
    with pytest.raises(ValueError, match="Installation cancelled"):
        confirm()
    summary = capsys.readouterr().out
    for value in (str(tmp_path / "disk"), "Example SSD", "SN123", "84.0 GiB"):
        assert value in summary
    args = [arg for call in installer.run.call_args_list for arg in call.args]
    assert [arg for arg in args if "system.drv" in str(arg)] == ["system.drv"]


@pytest.mark.parametrize(
    "change,usage,parts,message",
    [
        ({"disk-seq": 2}, disk_usage(), PARTITIONS, "identity changed"),
        ({}, disk_usage(part_fs="zfs_member"), PARTITIONS, "LVM or ZFS member"),
        ({}, disk_usage(), CONFLICT, "atlas-luks"),
    ],
    ids=["drive-replaced", "joined-pool", "label-conflict"],
)
def test_target_rechecked_after_confirmation(
    installer, confirm, monkeypatch, probe_output, change, usage, parts, message
):
    def approve(_):
        installer.block_devices.return_value[0].update(change)
        probe_output.side_effect = [usage, SIGNATURES, parts]
        return "ERASE"

    monkeypatch.setattr("builtins.input", approve)
    with pytest.raises(ValueError, match=message):
        confirm()
