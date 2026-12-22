import json
from pathlib import Path
from unittest.mock import Mock

import pytest


def test_storage_requires_selected_pool(installer, tmp_path, monkeypatch, probe_output):
    pool = tmp_path / "pool-root"
    pool.touch()
    monkeypatch.setattr(installer.seed, "POOL_DEVICE", pool)
    esp = "/dev/vda1"
    swap = installer.seed.SWAP_DEVICE
    mounts = {
        "/target": "tmpfs / tmpfs",
        "/target/boot": f"vfat / {esp}",
    }
    selected = {"type": "disk", "maj:min": "252:0", "disk-seq": 1}
    labels = {"ESP": "atlas-esp", "luks": "atlas-luks"}
    crypt = {"type": "crypt", "maj:min": "253:0"}
    luks = {"type": "part", "partlabel": labels["luks"]}
    active = {"type": "lvm", "mountpoints": ["[SWAP]"]}
    chains = {
        esp: [{"type": "part", "partlabel": labels["ESP"]}, selected],
        pool: [{"type": "lvm"}, crypt, luks, selected],
        swap: [active, crypt, luks, selected],
    }
    target = tmp_path / "target"
    volumes = {
        "/nix": "@nix",
        "/persist": "@persist",
        "/var/tmp": "@tmp",
        "/var/log": "@log",
        "/var/cache": "@cache",
        "/.snapshots": "@snapshots",
    }
    for mount, name in volumes.items():
        (target / mount[1:]).mkdir(parents=True)
        mounts[f"/target{mount}"] = f"btrfs /{name} {pool}"

    def prepare(mounts, chains):
        def probe(*args):
            if args[0] == "findmnt":
                return mounts[str(args[args.index("-M") + 1]).removeprefix(str(tmp_path))]
            return json.dumps({"blockdevices": chains[args[-1]]})

        probe_output.side_effect = probe
        installer.verify_mounts(target, selected, labels, volumes)

    prepare(mounts, chains)
    with pytest.raises(ValueError, match=r"Wrong mount: .*/target"):
        prepare(mounts | {"/target": f"btrfs / {pool}"}, chains)
    with pytest.raises(ValueError, match=r"Wrong mount: .*/target/persist"):
        prepare(mounts | {"/target/persist": f"btrfs /@cache {pool}"}, chains)
    marker = target / "var/log/.hidden"
    marker.touch()
    with pytest.raises(ValueError, match="Nonempty volume"):
        prepare(mounts, chains)
    installer.seed.check_target_mounts(target, volumes)
    marker.unlink()
    other_pool = tmp_path / "other-pool"
    other_pool.touch()
    with pytest.raises(ValueError, match="Unexpected pool volume"):
        prepare(mounts | {"/target/nix": f"btrfs /@nix {other_pool}"}, chains)

    # A second drive can have the same labels and encryption stack.
    other = {"type": "disk", "maj:min": "252:16", "disk-seq": 2}
    for device, chain in chains.items():
        with pytest.raises(ValueError, match=f"{Path(device).name} is not on the selected drive"):
            prepare(mounts, chains | {device: [*chain[:-1], other]})
    with pytest.raises(ValueError, match="swap is not on the selected drive"):
        prepare(mounts, chains | {swap: [active, luks, selected]})
    other_mapper = crypt | {"maj:min": "253:1"}
    with pytest.raises(ValueError, match="Expected active swap"):
        prepare(mounts, chains | {swap: [active, other_mapper, luks, selected]})
    inactive = active | {"mountpoints": [None]}
    with pytest.raises(ValueError, match="Expected active swap"):
        prepare(mounts, chains | {swap: [inactive, crypt, luks, selected]})
    luks["partlabel"] = "other-luks"
    with pytest.raises(ValueError, match="pool-root is not on the selected drive"):
        prepare(mounts, chains)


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


@pytest.mark.parametrize(
    "profile,volume,error",
    [
        ("/nix/store/other", "@persist", "profile differs"),
        ("/nix/store/system", "@other", "manifest differs"),
    ],
)
def test_install_mismatch_stops_before_seeding(
    installer, probe_output, tmp_path, profile, volume, error
):
    plan = {"system": "/nix/store/system", "manifest": {"mounts": {"/persist": "@persist"}}}
    probe_output.side_effect = [profile, json.dumps({"mounts": {"/persist": volume}})]
    installer.run = Mock()
    with pytest.raises(ValueError, match=error):
        installer.seed_system(tmp_path, plan, tmp_path, "$y$j9T$salt$hash")
    installer.run.assert_not_called()
