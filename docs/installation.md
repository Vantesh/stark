# Installation

> [!WARNING]
> **Installation erases the selected drive**, including snapshots and TPM
> unlock tokens. Verify your backup on another drive. Include any
> [Secure Boot signing keys](secure-boot.md#back-up-signing-keys) and the
> host's age key (`/var/lib/nix-secrets/key.txt`) if present.

## Requirements

- An x86-64 machine with UEFI, internet access and a [NixOS installer USB](https://nixos.org/download/).
- A standalone drive with at least 52 GiB plus [swap](storage.md#swap-and-hibernation).
  Choose hibernation before installing. It requires swap the size of RAM;
  otherwise the installer caps swap at 8 GiB.
- Use [Stark’s disk layout](storage.md#disk-layout). For custom mounts,
  follow the [manual installation notes](configuration.md#profiles).

## Boot from USB

Disable Secure Boot, boot the USB in UEFI mode and connect to the internet.
If reinstalling, leave the encrypted drive locked.

Don’t select a member of an array, LVM group or ZFS pool, even if the
other drives are disconnected. Visible Btrfs filesystems must be single-device.

Stark needs the names `pool` and `cryptroot` for the new drive. Disconnect
unrelated drives using either name. Run `sudo vgs` and **stop if it fails
or lists `pool`**.

## Start the installer

On the NixOS live system, run:

```sh
nix --extra-experimental-features 'nix-command flakes' run github:Vantesh/stark#install
```

## Choose a host

Select a saved host only if it matches your hardware and identity.
Otherwise enter `n` to create a desktop host. Choose a permanent
[hostname](configuration.md#hostnames-and-partition-labels) and
[login name](configuration.md#installation-identity).

### Customize before installing

With flakes enabled, use a trusted checkout on `main` instead of the
remote installer. Stark installs local `main` plus the new host.
Commit changes to existing hosts first.

1. Run `nix run .#install -- --local . --generate friday`.
2. [Edit the host](configuration.md#hosts) in `hosts/friday/`. Run
   `git add -N PATH` for any extra files you create.
3. Run `nix run .#install -- --local . --host friday`.

## Install the system

1. Select the drive.
2. Enter your login password and confirm it.
3. Check the **model, serial number, size and drive ID**. Type `ERASE` to
   confirm that Stark can erase the entire drive.
4. Enter the LUKS passphrase twice. You’ll use it to unlock the drive.

If installation stops after formatting starts, [inspect the drive](recovery.md#inspect-from-a-live-usb)
before retrying.

## First boot

After installation succeeds, run `sudo reboot` with Secure Boot **off**.
Remove the USB as the machine restarts. Unlock the drive and log in.
Use your login password for `sudo`. Keep the checkout at `~/Projects/stark`.

For [recovery](recovery.md#identify-the-drive), save the drive model and
serial number **off this machine**, along with the UUID of the `crypto_LUKS`
partition directly above `cryptroot`:

```sh
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
```

Before rebuilding, [restore the age key](secrets.md#restore-the-private-age-key)
if using `profiles.secrets` and [prepare signing keys](secure-boot.md)
if using Lanzaboote. Jarvis requires both.

### Save a new host

The new host is staged in the installed checkout. Unless you configured a
[shared identity](configuration.md#share-an-identity-across-hosts), set your
Git identity before committing:

```sh
git config --global user.name "Your Name"
git config --global user.email "you@example.org"

cd ~/Projects/stark
git diff --cached
git commit -m "feat(hosts): add friday"
```

### Next steps

- Restore personal folders and [application data](recovery.md#restore-application-data).
- [Customize the host](configuration.md) and [apply your changes](maintenance.md#rebuild).
