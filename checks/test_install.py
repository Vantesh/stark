import json
import os
import shlex
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "install"


@pytest.fixture
def installer():
    module = ModuleType("install")
    module.__file__ = str(SCRIPT)
    SourceFileLoader("install", str(SCRIPT)).exec_module(module)
    return module


def write_host(host):
    host.mkdir(parents=True)
    for name in ("default.nix", "hardware.nix"):
        (host / name).write_text("{}\n")


def test_login_name(installer):
    assert installer.seed.login_name("a" * 31) == "a" * 31
    with pytest.raises(ValueError, match="Invalid login name"):
        installer.seed.login_name("a" * 32)
    with pytest.raises(ValueError, match="Invalid login name"):
        installer.seed.login_name("root")


def test_host_discovery_requires_a_complete_local_host(installer, tmp_path):
    host = tmp_path / "atlas"
    write_host(host)
    assert installer.valid_host(host)
    (tmp_path / "link").symlink_to(host)
    assert not installer.valid_host(tmp_path / "link")
    (host / "hardware.nix").unlink()
    assert not installer.valid_host(host)
    (host / "hardware.nix").symlink_to("default.nix")
    assert not installer.valid_host(host)


@pytest.fixture
def saved_host(installer, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    installer.run("git", "init", "-qb", "main")
    saved = Path("hosts/orion")
    write_host(saved)
    Path(".gitignore").write_text("*.ignored\n")
    installer.run("git", "add", ".")
    installer.run(
        "git", "-c", "user.email=test@example.org", "-c", "user.name=Test", "commit", "-qm", "main"
    )

    # Use local trees as Nix archive sources, but run the real Git commands.
    real_output = installer.seed.output

    def output(*args):
        if args[0] == "nix":
            return json.dumps({"path": str(Path(args[-1]).resolve())})
        return real_output(*args)

    monkeypatch.setattr(installer.seed, "output", output)
    return saved


@pytest.mark.parametrize("change", ["modified", "staged", "untracked"])
def test_checkout_rejects_selected_host_changes(installer, saved_host, change):
    name = "extra.nix" if change == "untracked" else "hardware.nix"
    (saved_host / name).write_text("changed")
    if change == "staged":
        installer.run("git", "add", saved_host)
    with (
        pytest.raises(ValueError, match="hosts/orion differs from local main"),
        installer.checkout_archive(saved_host),
    ):
        pytest.fail("Archived a different host")


def test_checkout_accepts_unrelated_and_ignored_changes(installer, saved_host):
    (saved_host / "local.ignored").touch()
    Path(".gitignore").write_text("*.ignored\n*.tmp\n")
    with installer.checkout_archive(saved_host) as (_, clone, added):
        assert not added
        assert installer.valid_host(clone / saved_host)


def test_checkout_uses_main_plus_new_host_and_never_overwrites(
    installer, saved_host, tmp_path, monkeypatch
):
    (saved_host / "default.nix").write_text("uncommitted")
    Path("private").touch()
    with pytest.raises(ValueError, match="Host already exists"):
        installer.create_host("orion")

    new = Path("hosts/atlas")
    write_host(new)
    installer.run("git", "add", "-N", new)
    popen = subprocess.Popen

    def extract(args, **kwargs):
        shell = shlex.split(args[-1])
        return popen(shell[-3:], env=os.environ | {"HOME": str(tmp_path)}, **kwargs)

    with installer.checkout_archive(new) as (_, clone, added):
        assert added
        monkeypatch.setattr(subprocess, "Popen", extract)
        installer.deliver_checkout("/target", "alice", clone)
        checkout = tmp_path / "Projects/stark"
        assert (checkout / saved_host / "default.nix").read_text() == "{}\n"
        assert installer.valid_host(checkout / new)
        assert not (checkout / "private").exists()
        (checkout / "keep").touch()
        with pytest.raises(subprocess.CalledProcessError):
            installer.deliver_checkout("/target", "alice", clone)
        assert (checkout / "keep").exists()


@pytest.fixture
def probe_output(installer, monkeypatch):
    output = Mock()
    monkeypatch.setattr(installer.seed, "output", output)
    return output


def disk_usage(disk_fs=None, part_fs=None, mount=None, child="part"):
    return json.dumps(
        {
            "blockdevices": [
                {"path": "/dev/mock", "type": "disk", "fstype": disk_fs, "mountpoints": [None]},
                {"path": "/dev/mock1", "type": child, "fstype": part_fs, "mountpoints": [mount]},
            ]
        }
    )


@pytest.mark.parametrize(
    "child,mount", [("part", "/checkout"), ("part", "[SWAP]"), ("crypt", None)]
)
def test_busy_drive_is_ineligible(installer, probe_output, child, mount):
    installer.block_devices = lambda *_: [{"type": "disk", "size": 1}]
    probe_output.return_value = disk_usage(child=child, mount=mount)
    with pytest.raises(ValueError, match="mounts, active swap or dependent devices"):
        installer.check_target(Path("/dev/mock"))


@pytest.mark.parametrize(
    "usage,signatures",
    [
        (disk_usage(disk_fs="LVM2_member"), []),
        (disk_usage(part_fs="zfs_member"), []),
        (disk_usage(), [{"type": "LVM2_member"}]),
        (disk_usage(), [{"type": "zfs_member"}]),
    ],
)
def test_shared_storage_is_ineligible(installer, probe_output, usage, signatures):
    installer.block_devices = lambda *_: [{"type": "disk", "size": 1}]
    probe_output.side_effect = [usage, json.dumps({"signatures": signatures})]
    with pytest.raises(ValueError, match="LVM or ZFS member"):
        installer.check_target(Path("/dev/mock"))
    assert {"/dev/mock", "/dev/mock1"} <= set(probe_output.call_args.args)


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
    installer.check_target = Mock(
        side_effect=[
            ValueError("Active swap"),
            subprocess.CalledProcessError(1, ["sudo", "wipefs"]),
        ]
    )
    with pytest.raises(ValueError, match="No eligible whole drives"):
        installer.choose_disk()
    errors = capsys.readouterr().err
    assert "/by-id/busy" in errors and "Active swap" in errors
    assert "/by-id/failed" in errors and "wipefs" in errors
    assert "/dev/c" in errors and "no persistent ID" in errors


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
    probe_output.return_value = ""
    with pytest.raises(ValueError):
        installer.check_fresh_names()
    probe_output.side_effect = subprocess.CalledProcessError(5, "vgs")
    with pytest.raises(subprocess.CalledProcessError):
        installer.check_fresh_names()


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


def test_one_byte_below_minimum_is_rejected(installer, confirm):
    installer.block_devices.return_value[0]["size"] -= 1
    with pytest.raises(ValueError, match="at least 84 GiB"):
        confirm()


def test_conflicting_label_prevents_confirmation(confirm, probe_output):
    probe_output.side_effect = [disk_usage(), SIGNATURES, CONFLICT]
    with pytest.raises(ValueError, match="atlas-luks"):
        confirm()


def test_cancel_at_minimum_size(installer, confirm, tmp_path, monkeypatch, capsys):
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
def test_refuses_wrong_mounts_before_writing(installer, tmp_path, monkeypatch, wrong, message):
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
        "other_pool": {"/target/home": f"btrfs /@home {SCRIPT}"},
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
    assert f"TMPDIR={tmp_path}/nix" in build
    config = next(arg for arg in build if str(arg).startswith("NIX_CONFIG="))
    assert f"build-dir = {tmp_path}/nix" in config.splitlines()


def test_manifest_mismatch_stops_before_seeding(installer, probe_output, tmp_path):
    plan = {"system": "/nix/store/system", "manifest": '{"/srv": "0700"}'}
    probe_output.return_value = '{"/srv": "0755"}'
    installer.run = Mock()
    with pytest.raises(ValueError, match="manifest differs"):
        installer.seed_system(tmp_path, plan, tmp_path, "alice")
    installer.run.assert_not_called()


@pytest.fixture
def shadow(tmp_path):
    (tmp_path / "etc").mkdir()
    shadow = tmp_path / "etc/shadow"
    shadow.write_text("root:!:::::::\nalice:!:::::::\nservice:!:::::::\n")
    shadow.chmod(0o600)
    return shadow


def test_credentials(installer, tmp_path, shadow, monkeypatch, capsys):
    prompts = []
    hashes = iter(["$6$salt$first", "$6$salt$second"])

    def passwd(args, **kwargs):
        prompts.append(capsys.readouterr().out)
        account = args[-1].split()[1]
        shadow.write_text(shadow.read_text().replace(f"{account}:!", f"{account}:{next(hashes)}"))

    monkeypatch.setattr(subprocess, "run", passwd)
    installer.seed.credentials(tmp_path, "alice")
    admin, login = prompts
    assert "Administrator password (root)" in admin
    assert "Login password (alice)" in login
    assert shadow.read_text().splitlines() == [
        "root:$6$salt$first:::::::",
        "alice:$6$salt$second:::::::",
        "service:!:::::::",
    ]


@pytest.mark.parametrize(
    "result,message", [("!", "Missing password"), ("$broken", "Invalid password hash")]
)
def test_passwd_success_requires_a_hash(installer, tmp_path, shadow, monkeypatch, result, message):
    def passwd(*args, **kwargs):
        shadow.write_text(shadow.read_text().replace("root:!", f"root:{result}"))

    monkeypatch.setattr(subprocess, "run", passwd)
    with pytest.raises(SystemExit, match=message):
        installer.seed.credentials(tmp_path, "alice")


def test_rejects_readable_shadow(installer, tmp_path, shadow, monkeypatch):
    shadow.chmod(0o644)
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=AssertionError("Unsafe passwd")))
    with pytest.raises(SystemExit, match="permissions"):
        installer.seed.credentials(tmp_path, "alice")


def test_persisted_identity_must_pass_boot_checks(installer, tmp_path):
    seed = installer.seed
    names = seed.STATE["requiredMutable"] + seed.STATE["requiredPersistent"]
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("data")
    required = tmp_path / ".required"
    required.write_text("\n".join(names))
    with pytest.raises(SystemExit, match="Truncated"):
        seed.validate_identity(tmp_path)
    required.write_text("\n".join(names) + "\n")
    with pytest.raises(SystemExit, match="machine ID"):
        seed.validate_identity(tmp_path)
    (tmp_path / "etc/machine-id").write_text("a" * 32 + "\n")
    seed.validate_identity(tmp_path)
    required.write_text(required.read_text().replace("etc/shadow\n", ""))
    with pytest.raises(SystemExit, match="Invalid .required"):
        seed.validate_identity(tmp_path)
    required.write_text("\n".join(names) + "\n")
    shadow = tmp_path / "etc/shadow"
    shadow.unlink()
    shadow.symlink_to("passwd")
    with pytest.raises(SystemExit, match="unsafe etc/shadow"):
        seed.validate_identity(tmp_path)


def test_private_diagnostics(installer, monkeypatch, tmp_path, capsys):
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


def test_native_progress(installer, monkeypatch):
    ui = installer.ui
    monkeypatch.setattr(ui, "progress", "")
    activities = {}
    ui.nix_progress(b'@nix {"action":"start","type":104,"id":42}', activities)
    ui.nix_progress(b'@nix {"action":"result","type":105,"id":42,"fields":[3,8,1,0]}', activities)
    ui.nix_progress(b"@nix truncated", activities)
    assert ui.progress.strip() == "builds 3/8"
