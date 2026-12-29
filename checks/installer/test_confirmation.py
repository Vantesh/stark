import subprocess
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from checks.installer.fixtures import disk_usage

SIGNATURES = '{"signatures": [{"device":"mock1","type":"ext4","uuid":"original","offset":"0x438"}]}'
PARTITIONS = '{"blockdevices": []}'
CONFLICT = '{"blockdevices": [{"path": "/dev/b2", "partlabel": "atlas-luks", "pkname": "/dev/b"}]}'
BTRFS = "csum\t\t\t0x12345678 [match]\nnum_devices\t\t2"


@pytest.mark.parametrize(
    "names,properties,expected",
    [
        (
            ["ata-SSD", "wwn-0x111", "wwn-0x222"],
            "ID_WWN_WITH_EXTENSION=0x222",
            "wwn-0x222",
        ),
        (
            ["nvme-SSD", "nvme-SSD_1", "nvme-eui.123"],
            "ID_WWN=eui.123\nID_SERIAL=SSD_1\nID_NSID=1",
            "nvme-eui.123",
        ),
        (
            ["nvme-SSD_1", "nvme-SSD_1_1", "nvme-eui.123"],
            "ID_SERIAL=SSD_1_1\nID_NSID=1",
            "nvme-SSD_1_1",
        ),
        (["ata-SSD", "wwn-0x111"], "ID_WWN_WITH_EXTENSION=0x222", "ata-SSD"),
        (["virtio-target"], "ID_SERIAL=target", "virtio-target"),
    ],
    ids=["extended-wwn", "nvme-wwn", "namespace", "unverified-wwn", "virtio"],
)
def test_preferred_disk_alias(installer, tmp_path, probe_output, names, properties, expected):
    disk = tmp_path / "disk"
    disk.touch()
    installer.DISK_IDS = tmp_path / "by-id"
    installer.DISK_IDS.mkdir()
    for name in names:
        (installer.DISK_IDS / name).symlink_to(disk)
    probe_output.return_value = properties
    assert (
        installer.preferred_alias(disk, installer.disk_aliases()[disk])
        == installer.DISK_IDS / expected
    )


def test_failed_udev_probe_only_skips_affected_disk(installer, tmp_path, probe_output, monkeypatch):
    installer.DISK_IDS = tmp_path
    for name in ("ata-SSD", "wwn-0x111"):
        (tmp_path / name).symlink_to(tmp_path / "missing")
    target = tmp_path / "virtio-target"
    target.symlink_to(tmp_path / "disk")
    probe_output.side_effect = subprocess.CalledProcessError(1, "udevadm")
    installer.block_devices = lambda *_: [
        {"type": "disk", "name": str(tmp_path / name)} for name in ("missing", "disk")
    ]
    installer.check_target = lambda _: {"size": 1, "model": "SSD", "serial": "123"}
    monkeypatch.setattr("builtins.input", lambda _: "1")
    assert installer.choose_disk()[0] == target


def test_install_refuses_an_installed_system(installer, monkeypatch):
    monkeypatch.setattr(installer.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(installer.platform, "freedesktop_os_release", lambda: {"ID": "nixos"})
    with pytest.raises(ValueError, match="NixOS installer"):
        installer.check_install_prerequisites()


@pytest.fixture
def confirm(installer, tmp_path, monkeypatch, probe_output):
    disk = tmp_path / "disk"
    script = tmp_path / "disko"
    script.touch(mode=0o700)
    identity = {
        "type": "disk",
        "size": 84 * installer.GIB,
        "maj:min": "1:0",
        "disk-seq": 1,
        "model": "Example SSD",
        "serial": "SN123",
    }
    plan = {
        "user": "alice",
        "desktop": False,
        "hibernate": True,
        "checkout": "Projects/stark",
        "homeName": "alice",
        "substituters": [],
        "keys": [],
        "target": str(disk),
        "script": str(script),
        "manifest": {
            "mounts": {"/nix": "@nix", "/persist": "@persist", "/.snapshots": "@snapshots"}
        },
        "prepare": "disko.drv^out",
        "derivation": "system.drv",
        "sizesGiB": {"swap": 32, "esp": 5, "minimum": 84},
        "labels": {"luks": "atlas-luks"},
    }
    installer.block_devices = Mock(return_value=[identity.copy()])
    probe_output.side_effect = [disk_usage(), SIGNATURES]
    identity = installer.check_target(disk)
    probe_output.side_effect = [
        disk_usage(),
        SIGNATURES,
        PARTITIONS,
        "abc123",
    ]

    def run(*args):
        assert str(script) not in args
        assert "--yes-wipe-all-disks" not in args

    installer.run = run
    installer.prompt_password = Mock(return_value="$y$j9T$salt$hash")
    installer.confirmed_secret = Mock(return_value="disk fixture")
    installer.check_storage_name_conflicts = lambda: None
    installer.check_install_prerequisites = lambda: None
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("Asked to erase an unsafe drive"))

    installer.checkout_archive = lambda _: nullcontext((tmp_path, tmp_path, False))

    def confirm(**changes):
        installer.evaluate = lambda *_: plan | changes
        installer.install("atlas", disk, identity)

    return confirm


def test_profile_mismatch_stops_before_checkout_and_seeding(installer, confirm, probe_output):
    installer.confirm_target = Mock(return_value=("$y$j9T$salt$hash", None))
    installer.format_storage = Mock()
    installer.deliver_checkout = Mock()
    installer.seed_system = Mock()
    probe_output.side_effect = [disk_usage(), SIGNATURES, PARTITIONS] * 2 + ["/nix/store/other"]
    with pytest.raises(installer.InterruptedInstallError, match="profile differs"):
        confirm(system="/nix/store/system")
    installer.deliver_checkout.assert_not_called()
    installer.seed_system.assert_not_called()


@pytest.mark.parametrize(
    "changes,message",
    [
        ({"target": "/dev/other"}, "Target changed"),
        ({"user": "root"}, "Invalid login name"),
        ({"checkout": "../stark"}, "Expected Projects/repository"),
        ({"homeName": "../other"}, "Invalid login name"),
        ({"sizesGiB": {"swap": 32, "esp": 5, "minimum": 37}}, "Invalid install plan sizes"),
        ({"script": "/missing/disko"}, "Missing executable Disko script"),
        ({"manifest": {"mounts": {}}}, "Missing installation mounts"),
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


@pytest.mark.parametrize("checks", [1, 2])
def test_storage_name_conflicts_block_both_stages(installer, confirm, monkeypatch, checks):
    installer.check_storage_name_conflicts = Mock(
        side_effect=[None] * (checks - 1) + [ValueError("pool conflict")]
    )
    monkeypatch.setattr("builtins.input", lambda _: "ERASE")
    with pytest.raises(ValueError, match="pool conflict"):
        confirm()
    assert installer.confirmed_secret.call_count == checks - 1


def test_failed_hash_stops_before_erase(installer, confirm):
    installer.prompt_password.side_effect = subprocess.CalledProcessError(2, "mkpasswd")
    with pytest.raises(subprocess.CalledProcessError):
        confirm()


def test_lowercase_erase_cancels_at_minimum_size(confirm, tmp_path, monkeypatch, capsys):
    def answer(prompt):
        assert prompt == f"Type ERASE to erase {tmp_path / 'disk'}: "
        summary = capsys.readouterr().out
        for value in (str(tmp_path / "disk"), "Example SSD", "SN123", "84.0 GiB"):
            assert value in summary
        assert "/dev/mock1  32.00 GiB  part  ext4" in summary
        assert "main abc123" in summary
        assert "Headless" in summary
        assert "Hibernation on" in summary
        return "erase"

    monkeypatch.setattr("builtins.input", answer)
    with pytest.raises(ValueError, match="Installation cancelled"):
        confirm()


@pytest.mark.parametrize(
    "change,usage,report,message,signatures",
    [
        ({"disk-seq": 2}, disk_usage(), PARTITIONS, "identity changed", SIGNATURES),
        ({}, disk_usage(start=4096), PARTITIONS, "layout differs", SIGNATURES),
        ({}, disk_usage(), PARTITIONS, "layout differs", SIGNATURES.replace("original", "new")),
        ({}, disk_usage(part_fs="zfs_member"), PARTITIONS, "LVM or ZFS member", SIGNATURES),
        ({}, disk_usage(disk_fs="linux_raid_member"), PARTITIONS, "RAID member", SIGNATURES),
        ({}, disk_usage(part_fs="btrfs"), BTRFS, "Btrfs", SIGNATURES),
        ({}, disk_usage(), CONFLICT, "atlas-luks", SIGNATURES),
    ],
    ids=[
        "drive-replaced",
        "moved-partition",
        "changed-uuid",
        "joined-pool",
        "joined-raid",
        "joined-btrfs",
        "label-conflict",
    ],
)
def test_target_rechecked_after_confirmation(
    installer, confirm, monkeypatch, probe_output, change, usage, report, message, signatures
):
    def unlock(*args):
        installer.block_devices.return_value[0].update(change)
        probe_output.side_effect = [usage, signatures, report]
        return "disk fixture"

    monkeypatch.setattr("builtins.input", lambda _: "ERASE")
    installer.confirmed_secret.side_effect = unlock
    with pytest.raises(ValueError, match=message):
        confirm()
    assert any("DEVICE,TYPE,UUID,OFFSET" in call.args for call in probe_output.call_args_list)


def test_rejects_passphrase_interpreted_as_echo_options(installer, confirm, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "ERASE")
    installer.confirmed_secret.return_value = "-neE"
    with pytest.raises(ValueError, match="cannot use this passphrase"):
        confirm()
