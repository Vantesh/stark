import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        ("root", "Wrong mount: /target"),
        ("home", "Wrong mount: /target/home"),
        ("nix", "Wrong mount: /target/nix"),
        ("other_pool", "Unexpected pool volume at /target/home"),
        ("boot", "/dev/vdb1 is not on the selected drive"),
        ("pool", "pool-root is not on the selected drive"),
        ("swap", "/dev/pool/swap is not on the selected drive"),
        ("unencrypted", "/dev/pool/swap is not on the selected drive"),
        ("label", "pool-root is not on the selected drive"),
        ("mapper", "Expected active swap"),
        ("inactive", "Expected active swap"),
    ],
)
def test_storage_rejects_incorrect_mounts(installer, tmp_path, monkeypatch, wrong, message):
    pool = tmp_path / "pool-root"
    pool.touch()
    monkeypatch.setattr(installer.seed, "POOL_DEVICE", pool)
    esp = "/dev/vdb1" if wrong == "boot" else "/dev/vda1"
    mounts = {
        "/target": "tmpfs / tmpfs",
        "/target/home": f"btrfs /@home {pool}",
        "/target/nix": f"btrfs /@nix {pool}",
        "/target/boot": f"vfat / {esp}",
    }
    faults = {
        "root": {"/target": f"btrfs / {pool}"},
        "home": {"/target/home": mounts["/target/nix"]},
        "nix": {"/target/nix": mounts["/target/home"]},
        "other_pool": {"/target/home": f"btrfs /@home {Path(__file__)}"},
    }
    mounts.update(faults.get(wrong, {}))
    selected = {"type": "disk", "maj:min": "252:0", "disk-seq": 1}
    other = {"type": "disk", "maj:min": "252:16", "disk-seq": 2}
    labels = {"ESP": "atlas-esp", "luks": "atlas-luks"}
    crypt = {"type": "crypt", "maj:min": "253:0"}
    luks = {"type": "part", "partlabel": labels["luks"]}
    swap = {"type": "lvm", "mountpoints": [None] if wrong == "inactive" else ["[SWAP]"]}
    # Even the other drive has plausible labels and the expected encryption stack.
    chains = {
        esp: [{"type": "part", "partlabel": labels["ESP"]}, other if wrong == "boot" else selected],
        str(pool): [{"type": "lvm"}, crypt, luks, other if wrong == "pool" else selected],
        installer.seed.SWAP_DEVICE: [swap, crypt, luks, other if wrong == "swap" else selected],
    }
    if wrong == "unencrypted":
        chains[installer.seed.SWAP_DEVICE].remove(crypt)
    if wrong == "mapper":
        chains[installer.seed.SWAP_DEVICE][1] = {"type": "crypt", "maj:min": "253:1"}
    if wrong == "label":
        luks["partlabel"] = "other-luks"

    def probe(args, **kwargs):
        if args[0] == "findmnt":
            return mounts[str(args[args.index("-M") + 1])]
        return json.dumps({"blockdevices": chains[args[-1]]})

    installer.TARGET = Path("/target")
    installer.run = Mock()
    monkeypatch.setattr(subprocess, "run", Mock())
    monkeypatch.setattr(subprocess, "check_output", probe)
    with pytest.raises(ValueError, match=message):
        installer.prepare_storage(selected, {"script": "disko", "labels": labels})


def test_recipe_install_and_build_scratch_use_target(installer, tmp_path):
    installer.run = Mock()
    installer.install_system(tmp_path, {"derivation": "/nix/store/system.drv"}, "NIX_CONFIG=")
    copy = next(call.args for call in installer.run.call_args_list if "copy" in call.args)
    build = next(call.args for call in installer.run.call_args_list if "nixos-install" in call.args)
    assert copy[copy.index("--to") + 1] == tmp_path
    assert build[build.index("--root") + 1] == tmp_path
    assert "--no-root-password" in build
    assert f"TMPDIR={tmp_path}/nix" in build
    config = next(arg for arg in build if str(arg).startswith("NIX_CONFIG="))
    assert f"build-dir = {tmp_path}/nix" in config.splitlines()


def test_manifest_mismatch_stops_before_seeding(installer, probe_output, tmp_path):
    plan = {"system": "/nix/store/system", "manifest": '{"/srv": "0700"}'}
    probe_output.return_value = '{"/srv": "0755"}'
    installer.run = Mock()
    with pytest.raises(ValueError, match="manifest differs"):
        installer.seed_system(tmp_path, plan, tmp_path, "$y$j9T$salt$hash")
    installer.run.assert_not_called()
