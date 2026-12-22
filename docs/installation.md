# Installation

> [!WARNING]
> **Installation erases the selected drive**, including snapshots and TPM
> unlock tokens. Verify your backup on another drive. Include any
> [Secure Boot signing keys](secure-boot.md#back-up-signing-keys) and the
> host's age key (`/var/lib/nix-secrets/key.txt`) if present.

## Requirements

- An x86-64 machine with UEFI, internet access and a [NixOS installer USB](https://nixos.org/download/).
- A drive with at least 52 GiB plus [swap](storage.md#swap-and-hibernation).
  Without hibernation, swap is the size of RAM up to 8 GiB.

The installer requires [Stark’s disk layout](storage.md#disk-layout).

## Boot from USB

Disable Secure Boot and boot the USB in UEFI mode.
Connect to the internet. If you’re reinstalling, leave the
encrypted drive locked.

Choose a standalone drive. Stark rejects detected LVM, ZFS and RAID members
and requires a valid single-device superblock for any visible Btrfs filesystem.
Disconnecting the other drives doesn’t remove a drive from an array.

Stark needs the names `pool` and `cryptroot` for the new drive. Disconnect
unrelated drives using either name. Run `sudo vgs` and **stop if it fails
or lists `pool`**.

## Start the installer

On the NixOS live system, run:

```sh
nix --extra-experimental-features 'nix-command flakes' run github:Vantesh/stark#install
```

With flakes enabled, use `nix run github:Vantesh/stark#install`.
Stark uses the exact revision Nix fetched.

## Choose a host

Enter the number of a saved host, or `n` to create a desktop host.
For a new host, enter a permanent hostname and [login name](configuration.md#installation-identity).
[Partition labels depend on the hostname](configuration.md#hostnames-and-partition-labels).

To [customize a host](configuration.md#hosts) first, use a trusted checkout
on `main`. Generate the files with `nix run .#install -- --local . --generate friday`,
review `hosts/friday/` and run `git add -N PATH` for any extra files you
create. Install with
`nix run .#install -- --local . --host friday`.
Stark uses local `main` plus the new host. Commit changes to existing hosts first.

## Install the system

Stark requires a [working administrator account](configuration.md#installation-identity).

1. Select the drive.
2. Enter your login password and confirm it.
3. Check the **model, serial number, size and drive ID**. Type `ERASE` to
   confirm that Stark can erase the entire drive.
4. Enter the LUKS passphrase twice. You’ll use it to unlock the drive.

Stark shows live build output and finishes without further setup
prompts. If installation stops after formatting starts, inspect the drive
before retrying. See [recovery from USB](recovery.md#inspect-from-a-live-usb).

When installation completes, run `sudo reboot`.

## First boot

Reboot with Secure Boot **off** and remove the USB as the machine restarts.
Unlock the drive and log in. Use your login password for `sudo`, including
`sudo -i` and `sudo su`. The root password is locked.

For [recovery](recovery.md#identify-the-drive), save the drive model and
serial number **off this machine**, along with the UUID of the `crypto_LUKS`
partition directly above `cryptroot`:

```sh
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
```

On hosts using `profiles.secrets`, including Jarvis, restore the
[private age key](secrets.md#restore-the-private-age-key) to
`/var/lib/nix-secrets/key.txt` before the first rebuild.

If your host uses Lanzaboote, see [Secure Boot and TPM2 unlock](secure-boot.md)
for the first rebuild and key enrollment.

### Save a new host

The new host is staged in the installed checkout. Unless you configured a
[shared identity](configuration.md#share-an-identity-across-hosts), set your
Git identity before committing:

```sh
git config --global user.name "Your Name"
git config --global user.email "you@example.org"
```

```sh
cd ~/Projects/stark
git diff --cached
git commit -m "feat(hosts): add friday"
```

### Next steps

- Restore personal folders and [application data](recovery.md#restore-application-data).
- [Customize the host](configuration.md) and [apply your changes](maintenance.md#rebuild).
