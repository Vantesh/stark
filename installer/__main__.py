"""Generate a host or install Stark from a NixOS live system."""

import argparse
import getpass
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import warnings
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

from installer import seed, ui
from installer.hosts import NIX, create_host, require_host, saved_hosts
from installer.tui import BackError, Installer

GIB = 1024**3
ROOT = Path(__file__).resolve().parents[1]
DISK_IDS = Path("/dev/disk/by-id")
TARGET = Path("/run/stark-install")


run = ui.run


Disk = TypedDict(
    "Disk",
    {"size": int, "model": str | None, "serial": str | None, "maj:min": str, "disk-seq": int},
)


class Manifest(TypedDict):
    mounts: dict[str, str]
    accountMaps: list[str]


class Plan(TypedDict):
    desktop: bool
    hibernate: bool
    user: str
    homeName: str
    checkout: str
    substituters: list[str]
    keys: list[str]
    target: str
    system: str
    derivation: str
    manifest: Manifest
    script: str
    prepare: str
    sizesGiB: dict[str, int]
    labels: dict[str, str]


def check_install_prerequisites():
    if platform.machine() != "x86_64":
        raise ValueError("This installer requires an x86-64 machine.")
    release = platform.freedesktop_os_release()
    if release["ID"] != "nixos" or release.get("VARIANT_ID") != "installer":
        raise ValueError("Boot the NixOS installer image before installing.")
    if not Path("/sys/firmware/efi").is_dir():
        raise ValueError("Boot the NixOS live system in UEFI mode.")


def check_storage_name_conflicts():
    if os.path.lexists("/dev/mapper/cryptroot"):
        raise ValueError("/dev/mapper/cryptroot is already open. Close it before installing.")
    # Inactive volume groups need not have a directory in /dev.
    output = seed.output("sudo", "vgs", "--reportformat", "json", "-o", "vg_name")
    try:
        (report,) = json.loads(output)["report"]
        groups = report["vg"]
        if not isinstance(groups, list):
            raise TypeError
        names = [vg["vg_name"] for vg in groups]
        if not all(isinstance(name, str) and name for name in names):
            raise ValueError
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError("Invalid LVM report.") from error
    if os.path.lexists("/dev/pool") or "pool" in names:
        raise ValueError("LVM volume group pool or /dev/pool already exists.")


def ram_gib():
    ram = re.search(
        r"^MemTotal:\s+([1-9][0-9]*) kB$", Path("/proc/meminfo").read_text(), re.MULTILINE
    )
    if not ram:
        raise ValueError("Cannot determine target RAM.")
    return (int(ram[1]) + 1024**2 - 1) // 1024**2


def block_devices(columns: str, *devices: Path):
    return json.loads(seed.output("lsblk", "-Jbdp", "-o", columns, *devices))["blockdevices"]


def check_disk_usage(disk: Path):
    columns = "PATH,TYPE,FSTYPE,MOUNTPOINTS"
    devices = json.loads(seed.output("sudo", "lsblk", "-Jlp", "-o", columns, disk))
    usage = devices.get("blockdevices") if isinstance(devices, dict) else None
    if not isinstance(usage, list) or not usage:
        raise ValueError("Cannot determine target disk usage.")
    for index, node in enumerate(usage):
        if (
            not isinstance(node, dict)
            or not isinstance(node.get("path"), str)
            or not node["path"].startswith("/dev/")
            or not isinstance(node.get("mountpoints"), list)
            or "fstype" not in node
            or not isinstance(node["fstype"], str | None)
        ):
            raise ValueError("Cannot determine target disk usage.")
        expected_type = "disk" if index == 0 else "part"
        mounted = any(mount is not None for mount in node["mountpoints"])
        if node.get("type") != expected_type or mounted:
            raise ValueError("The target has mounts, active swap or dependent devices.")
    # Probe past stale udev data for storage shared with other drives.
    paths = [node["path"] for node in usage]
    report = json.loads(
        seed.output("sudo", "wipefs", "--json", "--output", "DEVICE,TYPE", "--", *paths)
    )
    signatures = report.get("signatures") if isinstance(report, dict) else None
    if not isinstance(signatures, list) or any(
        not isinstance(item, dict)
        or not isinstance(item.get("type"), str)
        or not item["type"].strip()
        for item in signatures
    ):
        raise ValueError("Cannot determine target disk signatures.")
    types = {node["fstype"] for node in usage}
    types.update(signature["type"] for signature in signatures)
    if types & {"LVM1_member", "LVM2_member", "zfs_member"}:
        raise ValueError("The target contains an LVM or ZFS member.")
    if any(kind and kind.endswith("_raid_member") for kind in types):
        raise ValueError("The target contains a RAID member.")

    btrfs = {node["path"] for node in usage if node["fstype"] == "btrfs"}
    for signature in signatures:
        if signature["type"] == "btrfs":
            matches = [path for path in paths if Path(path).name == signature.get("device")]
            if len(matches) != 1:
                raise ValueError("Cannot identify the Btrfs device.")
            btrfs.add(matches[0])
    # The superblock counts even disconnected devices.
    for path in btrfs:
        info = seed.output("sudo", "btrfs", "inspect-internal", "dump-super", path)
        if not re.search(r"^csum\s+0x[0-9a-f]+ \[match\]$", info, re.MULTILINE):
            raise ValueError("Cannot verify the Btrfs superblock.")
        if re.findall(r"^num_devices[ \t]+(.+)$", info, re.MULTILINE) != ["1"]:
            raise ValueError("The target must use single-device Btrfs.")


def check_target(disk: Path, minimum_gib: int = 0) -> Disk:
    devices = block_devices("TYPE,MAJ:MIN,DISK-SEQ,SIZE,MODEL,SERIAL", disk)
    if len(devices) != 1 or devices[0]["type"] != "disk":
        raise ValueError(f"Configured target is not a whole disk: {disk}")
    identity = devices[0]
    if identity["size"] < minimum_gib * GIB:
        raise ValueError(f"This encrypted layout requires a drive of at least {minimum_gib} GiB.")
    check_disk_usage(disk)
    if not identity["maj:min"] or not identity["disk-seq"]:
        raise ValueError("Cannot identify target disk.")
    return identity


def preferred_alias(device: Path, aliases: dict[str, Path]) -> Path:
    fallback = min(aliases.values())
    if len(aliases) == 1 or not any(name.startswith(("wwn-", "nvme-")) for name in aliases):
        return fallback

    output = seed.output("udevadm", "info", "--query=property", "--name", device)
    properties = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    wwn = properties.get("ID_WWN", "")
    extended = properties.get("ID_WWN_WITH_EXTENSION") or wwn
    if extended and f"wwn-{extended}" in aliases:
        return aliases[f"wwn-{extended}"]
    if wwn and f"nvme-{wwn}" in aliases:
        return aliases[f"nvme-{wwn}"]
    # udev includes the namespace in ID_SERIAL but also creates a legacy link without it.
    nsid = properties.get("ID_NSID")
    serial = properties.get("ID_SERIAL", "")
    if nsid and serial.endswith(f"_{nsid}"):
        return aliases.get(f"nvme-{serial}", fallback)
    return fallback


def disk_aliases():
    aliases: dict[Path, dict[str, Path]] = {}
    for alias in DISK_IDS.glob("*"):
        if alias.is_symlink() and re.fullmatch(r"[a-zA-Z0-9_:.+-]+", alias.name):
            aliases.setdefault(alias.resolve(), {})[alias.name] = alias
    return aliases


def choose_disk():
    aliases = disk_aliases()
    candidates = []
    rejected: list[str] = []
    for device in block_devices("NAME,TYPE"):
        if device["type"] != "disk":
            continue
        disk = Path(device["name"])
        if disk not in aliases:
            rejected.append(f"{disk}: no persistent ID.")
            continue
        try:
            disk = preferred_alias(disk, aliases[disk])
            identity = check_target(disk)
        except (ValueError, subprocess.CalledProcessError) as error:
            rejected.append(f"{disk}: {ui.explain(error)}")
            continue
        candidates.append((disk, identity))
    if ui.screen:
        options = [describe_disk(path.resolve(), info) for path, info in candidates]
        index = int(
            ui.screen.ask(
                "2. Storage",
                "Choose the drive to erase. You will review its partitions next.\n"
                if candidates
                else "No eligible drives. Go back and reopen Storage to rescan.\n",
                choices=rejected + options + ["Back"],
                disabled=len(rejected),
            )
        ) - len(rejected)
        if index == len(candidates):
            raise BackError
        return candidates[index]
    for reason in rejected:
        print(f"Skipping {reason}", file=sys.stderr)
    for i, item in enumerate(candidates, 1):
        print(f"{i}. {describe_disk(*item)}")
    if not candidates:
        raise ValueError("No eligible whole drives with a persistent ID.")
    selection = input("Choose the drive (number, q to cancel): ")
    if selection.lower() == "q":
        raise ValueError("Installation cancelled.")
    if not re.fullmatch("[0-9]+", selection) or not 1 <= int(selection) <= len(candidates):
        raise ValueError("Invalid drive selection.")
    return candidates[int(selection) - 1]


def describe_disk(disk: Path, identity: Disk):
    model = identity["model"] or "unknown model"
    serial = identity["serial"] or "no serial"
    return f"{disk}  {identity['size'] / GIB:.1f} GiB, {ascii(model)[1:-1]}, {ascii(serial)[1:-1]}"


def recheck_target(identity: Disk, plan: Plan):
    check_storage_name_conflicts()
    disk = Path(plan["target"])
    if check_target(disk, plan["sizesGiB"]["minimum"]) != identity:
        raise ValueError("Disk identity changed; cancelling.")
    labels = plan["labels"].values()
    partitions = json.loads(seed.output("lsblk", "-Jlp", "-o", "PATH,PKNAME,PARTLABEL"))
    target = str(disk.resolve())
    for part in partitions["blockdevices"]:
        if part["partlabel"] in labels and part["pkname"] != target:
            raise ValueError(
                f"{part['path']} on another drive has partition label {part['partlabel']}. "
                "Disconnect that drive before installing."
            )


def prepare_tools(plan: Plan, source: Path, nix_config: str, build_link: Path):
    # Only Disko requests ^out. Keep the system recipe and source alive until installation ends.
    run(
        "sudo",
        "env",
        "-u",
        "TMPDIR",
        nix_config,
        "nix",
        "build",
        "-L",
        "--out-link",
        build_link,
        plan["prepare"],
        plan["derivation"],
        source,
    )
    if not os.access(plan["script"], os.X_OK):
        raise ValueError("Missing executable Disko script.")


def validate_plan(disk: Path, plan: Plan):
    if plan["target"] != str(disk):
        raise ValueError("Target changed during evaluation.")
    sizes = plan["sizesGiB"]
    esp, swap, minimum = sizes["esp"], sizes["swap"], sizes["minimum"]
    if not all(type(n) is int and n > 0 for n in (esp, swap, minimum)) or minimum <= esp + swap:
        raise ValueError("Invalid install plan sizes in GiB.")
    if not plan["manifest"].get("mounts"):
        raise ValueError("Missing installation mounts")


def confirm_target(host: str, identity: Disk, plan: Plan, checkout: Path):
    disk = Path(plan["target"])
    esp, swap = plan["sizesGiB"]["esp"], plan["sizesGiB"]["swap"]
    if ui.screen:
        layout = seed.output("lsblk", "-nr", "-o", "NAME,SIZE,TYPE,FSTYPE", disk)
        revision = seed.output("git", "-C", checkout, "rev-parse", "--short", "HEAD")
        review = (
            f"System    {host}  ·  {plan['user']}  ·  main {revision}\n"
            f"          {'Desktop' if plan['desktop'] else 'Headless'}  ·  Hibernation "
            f"{'on' if plan['hibernate'] else 'off'}\n\n"
            f"Target    {describe_disk(disk, identity)}\n"
            "          All partitions and snapshots will be erased.\n\n"
            f"Layout    EFI {esp} GiB · Encrypted swap {swap} GiB · Remaining Btrfs\n"
            f"\nExisting partitions\n{layout}"
        )
        ui.screen.ask(
            "3. Check the system and drive",
            review,
            choices=["Continue to login and disk passwords"],
        )
        hashed = prompt_password(plan["user"])
        passphrase = disk_password()
        if (
            ui.screen.ask("5. Type ERASE to erase this drive and install", review, danger=True)
            != "ERASE"
        ):
            raise BackError("Confirmation did not match ERASE. Drive unchanged.")
        return hashed, passphrase
    hashed = prompt_password(plan["user"])
    ui.heading("Fresh installation")
    ui.fields(
        Host=host,
        Drive=disk,
        Model=identity["model"] or "unknown",
        Serial=identity["serial"] or "unknown",
        Size=f"{identity['size'] / GIB:.1f} GiB",
        EFI=f"{esp} GiB",
        Swap=f"{swap} GiB encrypted",
        Btrfs="remaining space",
    )
    print("This will erase the entire disk.")
    if input(f"Type ERASE to erase {disk}: ") != "ERASE":
        raise ValueError("Installation cancelled.")
    return hashed, None


def archive_source(checkout: Path | str) -> Path:
    archive = seed.output(*NIX, "flake", "archive", "--json", checkout)
    return Path(json.loads(archive)["path"])


@contextmanager
def checkout_archive(host_dir: Path):
    ui.note("Prepare local main checkout")
    with tempfile.TemporaryDirectory() as temporary:
        checkout = Path(temporary) / "checkout"
        run(
            "git",
            "clone",
            "--no-local",
            "--single-branch",
            "--branch",
            "main",
            "--no-tags",
            ".",
            checkout,
        )
        origin = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        # Do not copy local paths, credentials, or other settings from the live checkout.
        if re.fullmatch(r"(?:https://|git@)[\w.-]+[/:][\w.-]+/[\w.-]+", origin):
            run("git", "-C", checkout, "remote", "set-url", "origin", origin)
        else:
            run("git", "-C", checkout, "remote", "remove", "origin")
        if (checkout / "hosts").is_symlink():
            raise ValueError("Cannot install: hosts is a symlink on main.")
        added_host = not os.path.lexists(checkout / host_dir)
        if seed.output("git", "ls-files", "--others", "--exclude-standard", "--", host_dir):
            raise ValueError(
                f"{host_dir} has untracked files. Add the intended files to Git first."
            )
        if added_host:
            live_source = archive_source(".")
            require_host(live_source / host_dir, "in the live archive")
            run("git", "-C", checkout, f"--work-tree={live_source}", "add", "-f", "--", host_dir)
            run("git", "-C", checkout, "restore", "--worktree", "--", host_dir)
        else:
            revision = seed.output("git", "-C", checkout, "rev-parse", "HEAD")
            if seed.output("git", "diff", "--name-only", revision, "--", host_dir):
                raise ValueError(
                    f"{host_dir} differs from local main. Commit the host on main first."
                )
        require_host(checkout / host_dir, "on main")
        source = archive_source(checkout)
        require_host(source / host_dir, "in the main archive")
        policy = host_dir / "persist.json"
        if os.path.lexists(policy) and not (source / policy).is_file():
            raise ValueError(f"{policy} is missing from the installation archive.")
        yield source, checkout, added_host


def deliver_checkout(target: Path, user: str, checkout: Path, destination: Path):
    # Extract as the installed user, then publish without replacing an existing checkout.
    script = """\
set -eu
cd -P -- "$1"
test "$PWD" = "$1"
stage=$(mktemp -d .stark.XXXXXX)
trap 'rm -rf -- "$stage"' EXIT
tar -xf - -C "$stage"
mv -T --update=none-fail -- "$stage" "$2"
"""
    parent = str(destination.parent)
    command = "PATH=/nix/var/nix/profiles/system/sw/bin " + shlex.join(
        ["runuser", "-u", user, "--", "bash", "-c", script, "deliver", parent, destination.name]
    )
    args = ["sudo", "nixos-enter", "--silent", "--root", target, "-c", command]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as extract:
        assert extract.stdin is not None
        with tarfile.open(fileobj=extract.stdin, mode="w|") as files:
            for path in checkout.iterdir():
                files.add(path, arcname=path.name)
    if extract.returncode:
        raise subprocess.CalledProcessError(extract.returncode, args)


def evaluate(source: Path, host: str, disk: Path) -> Plan:
    for required in (
        "installer/seed.py",
        "installer/host.json",
    ):
        if not (source / required).is_file():
            raise ValueError(f"Missing {required} on main. Update main before installing.")
    profile = f"{source}#nixosConfigurations.{host}"
    ram = ram_gib()
    ui.note(f"Detected {ram} GiB RAM (rounded up)")
    apply = f'import {source}/installer/target.nix "{disk}" "{TARGET}" {ram}'
    return json.loads(seed.output(*NIX, "eval", "--json", profile, "--apply", apply))


def confirmed_secret(title: str, limit: int) -> str:
    if ui.screen:
        error = "Enter a value, then confirm it on the next screen."
        while True:
            password = ui.screen.ask(f"4. {title}", error, secret=True)
            if (
                not password
                or len(password.encode()) > limit
                or any(c in password for c in "\0\n\r")
            ):
                error = f"Enter a single line of 1–{limit} bytes."
            elif password == ui.screen.ask(
                f"4. {title}", "Enter the same value again to confirm.", secret=True
            ):
                return password
            else:
                error = "Passwords differ. Try again."
    print(title, flush=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        while True:
            password = getpass.getpass("Password: ")
            if not password or any(c in password for c in "\0\n\r"):
                print("Enter a non-empty, single-line password.")
            elif len(password.encode()) > limit:
                print(f"The maximum password length is {limit} bytes.")
            elif password != getpass.getpass("Confirm password: "):
                print("Passwords differ. Try again.")
            else:
                return password


def prompt_password(account: str) -> str:
    password = confirmed_secret(
        f"Set login and sudo password for {account}" if ui.screen else f"Set password ({account})",
        511,
    )
    hashed = subprocess.check_output(
        ["mkpasswd", "--method=yescrypt", "--stdin"], input=password + "\n", text=True
    ).strip()
    return seed.login_hash(hashed)


def install(host: str, disk: Path, identity: Disk):
    host_dir = Path("hosts") / host
    with (
        checkout_archive(host_dir) as (source, checkout, generated),
        tempfile.TemporaryDirectory() as temp,
    ):
        ui.heading("Evaluate host configuration")
        plan = evaluate(source, host, disk)
        user = seed.login_name(plan["user"])
        home = Path("/persist/home") / seed.login_name(plan["homeName"])
        destination = seed.checkout_path(plan["checkout"])
        nix_config = "\n".join(
            [
                "NIX_CONFIG=experimental-features = nix-command flakes",
                "extra-substituters = " + " ".join(plan["substituters"]),
                "extra-trusted-public-keys = " + " ".join(plan["keys"]),
            ]
        )
        validate_plan(disk, plan)
        recheck_target(identity, plan)
        ui.heading("Prepare Disko tools")
        prepare_tools(plan, source, nix_config, Path(temp) / "result")
        hashed, passphrase = confirm_target(host, identity, plan, checkout)
        prepare_storage(identity, plan, passphrase)
        ui.heading("Build and install on the SSD")
        ui.note("No more prompts expected. This can take a while.")
        install_system(TARGET, plan, nix_config)
        ui.heading("Deliver checkout")
        deliver_checkout(TARGET, user, checkout, home / destination)
        ui.heading("Accounts and persistence")
        seed_system(TARGET, plan, source, hashed)
        if ui.screen:
            message = f"{host}  ·  {user}  ·  ~/{destination}\n"
            if generated:
                message += f"Commit the staged {host_dir}/ on first boot.\n"
            ui.screen.call_from_thread(
                ui.screen.finish,
                "Installation complete",
                message + "\nRun sudo reboot and remove the USB. Unlock with your LUKS passphrase.",
                0,
            )
            return
        ui.heading(f"Installation complete  {ui.elapsed()}")
        ui.fields(Host=host, Login=user, Checkout=f"~/{destination}")
        if generated:
            print(f"{host_dir}/ is staged in the installed checkout. Commit it when ready.")
        print("Remove the USB when restarting. Reboot when ready: sudo reboot")


def check_ancestry(device: str | Path, types: list[str], label: str, identity: Disk):
    columns = "TYPE,MAJ:MIN,DISK-SEQ,PARTLABEL,MOUNTPOINTS"
    chain = json.loads(seed.output("lsblk", "-Jsl", "-o", columns, device))["blockdevices"]
    if (
        [node["type"] for node in chain] != types
        or chain[-2]["partlabel"] != label
        or chain[-1]["maj:min"] != identity["maj:min"]
        or chain[-1]["disk-seq"] != identity["disk-seq"]
    ):
        raise ValueError(f"{device} is not on the selected drive's {label} partition.")
    return chain


def verify_mounts(target: Path, identity: Disk, labels: dict[str, str], mounts: dict[str, str]):
    seed.check_target_mounts(target, mounts, empty=True)
    esp = seed.mount_source(target / "boot", "vfat", "/")
    check_ancestry(esp, ["part", "disk"], labels["ESP"], identity)
    encrypted = ["lvm", "crypt", "part", "disk"]
    pool = check_ancestry(seed.POOL_DEVICE, encrypted, labels["luks"], identity)
    swap = check_ancestry(seed.SWAP_DEVICE, encrypted, labels["luks"], identity)
    if pool[1]["maj:min"] != swap[1]["maj:min"] or swap[0]["mountpoints"] != ["[SWAP]"]:
        raise ValueError("Expected active swap in the same encrypted pool as /nix.")


def disk_password():
    passphrase = confirmed_secret(
        "Set LUKS disk passphrase" + (" to unlock at boot" if ui.screen else ""), 512
    )
    # Disko passes this value through Bash's echo -n.
    if re.fullmatch("-[neE]+", passphrase):
        raise ValueError("Disko cannot use this passphrase. Choose a different one.")
    return passphrase


def prepare_storage(identity: Disk, plan: Plan, passphrase: str | None = None):
    ui.heading("Encrypt and mount")
    passphrase = passphrase or disk_password()
    ui.note("Recheck drive identity, signatures and conflicting labels")
    check_install_prerequisites()
    recheck_target(identity, plan)
    run("sudo", "mkdir", "-m", "0700", TARGET)
    try:
        if ui.screen:
            ui.screen.destructive = True
        # Supply Disko's two reads without pausing between the ancestry check and luksFormat.
        run(
            "sudo",
            "-n",
            "env",
            f"STARK_DISK={identity['maj:min']}:{identity['disk-seq']}",
            plan["script"],
            "--yes-wipe-all-disks",
            stdin=(passphrase + "\n") * 2,
        )
        ui.note("Verify mounts, encrypted pool and active swap")
        verify_mounts(TARGET, identity, plan["labels"], plan["manifest"]["mounts"])
        ui.note("Storage ready, swap active")
    except (Exception, KeyboardInterrupt):
        # rmdir only succeeds if Disko left an empty, unmounted directory.
        subprocess.run(["sudo", "rmdir", TARGET], check=False, stderr=subprocess.DEVNULL)
        ui.note("Storage preparation incomplete. The disk may have been formatted.")
        raise


def install_system(target: Path, plan: Plan, nix_config: str):
    ui.note("Copy evaluated recipe to target store")
    tmp = target / "nix"
    config = f"{nix_config}\nbuild-dir = {tmp}\nmin-free = 0"
    env = ("sudo", "env", f"TMPDIR={tmp}", config)
    # Trust local inputs like nixos-install does; remote caches still require signatures.
    drv = plan["derivation"]
    run(
        *env,
        "nix",
        "copy",
        "--from",
        "auto",
        "--no-check-sigs",
        "--to",
        target,
        drv,
    )
    ui.note("Install system and bootloader using target store")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".nix") as expression:
        expression.write(f"{{ config.system.build.toplevel = import {drv}; }}")
        expression.flush()
        run(
            *env,
            "nixos-install",
            "--root",
            target,
            "--file",
            expression.name,
            "--no-channel-copy",
            "--no-root-password",
        )
    profile = Path("/nix/var/nix/profiles/system")
    chroot = ["sudo", "chroot", target]
    if seed.output(*chroot, profile / "sw/bin/readlink", "-f", profile) != plan["system"]:
        raise ValueError("Installed system profile differs from the plan.")


def seed_system(target: Path, plan: Plan, source: Path, hashed: str):
    run(
        "sudo",
        sys.executable,
        source / "installer/seed.py",
        "--",
        plan["user"],
        target,
        json.dumps(plan["manifest"]),
        plan["checkout"],
        stdin=hashed,
    )


def parse_args(hosts: list[str]):
    parser = argparse.ArgumentParser(
        prog="stark-install",
        description=__doc__,
        epilog=f"Saved hosts: {', '.join(hosts) or 'none'}.",
        allow_abbrev=False,
    )
    action = parser.add_mutually_exclusive_group()
    parser.add_argument(
        "--plain", action="store_true", help="use line prompts instead of the full-screen installer"
    )
    action.add_argument("--generate", metavar="NAME", help="create a desktop host and exit")
    action.add_argument("--host", metavar="NAME", help="install a saved host (erases a drive)")
    args = parser.parse_args()
    if args.host is not None and args.host not in hosts:
        parser.error(
            f"Unknown or incomplete host: {args.host!r}. Use --generate NAME for a new host."
        )
    return args


def choose_host(hosts: list[str]):
    ui.heading("Choose a host")
    for i, host in enumerate(hosts, 1):
        print(f"  {i}. {host}")
    choice = input("Host number, n for a new host, q to cancel: ")
    if choice == "n":
        host = input("Hostname: ")
        create_host(host)
        return host
    if choice == "q":
        raise ValueError("Installation cancelled.")
    if not choice.isdecimal() or not 1 <= int(choice) <= len(hosts):
        raise ValueError("Invalid host selection.")
    return hosts[int(choice) - 1]


def select_configuration(app: Installer) -> str:
    hosts = saved_hosts()
    choice = app.ask(
        "1. Configuration",
        "Create a host for this hardware or use a saved configuration.\n",
        choices=["New machine", *hosts],
    )
    if choice != "0":
        return hosts[int(choice) - 1]

    name = app.ask("New hostname", "Use lowercase letters, digits and hyphens.")
    environment = app.ask(
        "Environment",
        f"Choose how you will use {name}.\n",
        choices=[
            "Desktop    Graphical session and CLI tools",
            "Headless   CLI tools only",
        ],
    )
    hibernation = app.ask(
        "Hibernation",
        f"Choose swap size for {name}. This creates the host configuration.\n",
        choices=[
            "Off   Swap capped at 8 GiB",
            "On    Reserve RAM-sized swap for hibernation",
        ],
    )
    ui.heading("Generate hardware configuration")
    create_host(name, desktop=environment == "0", hibernate=hibernation == "1")
    return name


def interactive(app: Installer, host: str | None):
    drive: tuple[Path, Disk] | None = None
    error = ""
    while not app.done:
        step = 0 if not host else 1 if not drive else 2
        guidance = (
            "Choose a saved host or create a new one.",
            "Choose the drive where you want to install Stark.",
            "Review the drive and layout before setting passwords. Nothing is erased yet.",
        )[step]
        storage = describe_disk(drive[0].resolve(), drive[1]) if drive else "Required"
        choice = app.ask(
            "Install Stark",
            f"{error}\n{guidance}\n" if error else f"{guidance}\n",
            selected=step,
            choices=[
                f"1. Configuration    {host or 'Required'}",
                f"2. Storage          {storage}",
                "3. Review installation",
                "Exit",
            ],
        )
        if choice == "3":
            return
        error = ""
        try:
            if choice == "0":
                host = select_configuration(app)
            elif choice == "1":
                ui.heading("Inspect drives")
                drive = choose_disk()
            elif host and drive:
                app.stages.clear()
                ui.heading("Prepare checkout")
                install(host, *drive)
                return
            else:
                error = "Select a configuration and drive first.\n"
        except BackError as exc:
            error = str(exc)
        except (
            ValueError,
            OSError,
            subprocess.SubprocessError,
            tarfile.TarError,
            KeyError,
            TypeError,
            IndexError,
        ) as exc:
            error = f"{ui.current}: {ui.explain(exc)}\n"
            if app.destructive:
                app.call_from_thread(
                    app.finish,
                    "Installation interrupted",
                    error
                    + "The disk may have been formatted. Do not retry.\nSee docs/recovery.md · Interrupted installation.",
                    1,
                )
                return


def main():
    os.chdir(ROOT)
    hosts = saved_hosts()
    args = parse_args(hosts)
    if args.generate is not None:
        ui.heading("Generate host")
        directory = create_host(args.generate)
        print(f"Review {directory}/ before running nix run . -- --local . --host {args.generate}")
        return
    ui.heading("Prerequisites")
    check_install_prerequisites()
    diff = ["git", "diff", "--quiet", "refs/heads/main", "--", "installer", "identity.nix"]
    if subprocess.run(diff, stderr=subprocess.PIPE, check=False).returncode:
        raise ValueError(
            "The installer and identity.nix must match local main. Commit the configuration together first."
        )
    if subprocess.run(["sudo", "-n", "-v"], check=False).returncode:
        raise ValueError("Use the NixOS installer image with passwordless sudo.")
    if (
        not args.plain
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.getenv("TERM", "dumb") != "dumb"
    ):
        app: Installer = Installer(lambda: interactive(app, args.host))
        ui.screen = app
        sys.exit(app.run())
    host = args.host or choose_host(hosts)
    ui.heading("Select drive")
    disk, identity = choose_disk()
    install(host, disk, identity)


def cli():
    try:
        try:
            main()
        except ValueError as error:
            if str(error) == "Installation cancelled.":
                sys.exit("Installation cancelled. Drive unchanged.")
            ui.failure(error)
            sys.exit(1)
        except (
            getpass.GetPassWarning,
            KeyError,
            IndexError,
            TypeError,
            OSError,
            subprocess.SubprocessError,
            tarfile.TarError,
        ) as error:
            ui.failure(error)
            sys.exit(1)
    except (EOFError, KeyboardInterrupt):
        sys.exit(f"\nStopped: {ui.current}  {ui.elapsed()}")


if __name__ == "__main__":
    cli()
