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

The installer requires [Stark's disk layout](storage.md#disk-layout).
A rebuild can't convert an older layout. To keep your current installation,
[import Stark modules](reuse.md) instead.

## Boot from USB

Disable Secure Boot and boot the USB in UEFI mode.
Connect to the internet. If you’re reinstalling, leave the
encrypted drive locked.

Stark needs the names `pool` and `cryptroot` for the new drive. Disconnect
unrelated drives using either name. Run `sudo vgs` and **stop if it fails
or lists `pool`**.

Clone Stark or your fork. If Python or Git is missing, run
`nix-shell -p python3 git` first.

```sh
git clone https://github.com/Vantesh/stark.git
cd stark
```

## Choose a host

The installer uses your local `main` branch, plus the selected host directory
if it’s new. Commit changes to shared profiles or the installer on `main` first.

### New host

Choose a permanent hostname in place of `friday`.
[Partition labels depend on it](configuration.md#hostnames-and-partition-labels).

To prepare a new host, run:

```sh
./install --generate friday
```

Enter your login name when prompted.

Review `hosts/friday/hardware.nix` and `hosts/friday/default.nix`.
The default is a desktop with encrypted storage. Make any changes to
`default.nix` before installing:

- **Headless:** Replace `profiles.desktop` with `profiles.shell`.
- **Remote login:** Set `services.openssh.enable = true;` and add your
  public key to `users.users.LOGIN.openssh.authorizedKeys.keys`, using your
  login in place of `LOGIN`. Root and password logins are disabled over SSH.
- **Hibernation:** Set `systemd.sleep.settings.Sleep.AllowHibernation = true;`
  to reserve enough swap for RAM. Rebuilds don't resize swap.

If you [add host files](configuration.md#hosts), run `git add -N hosts/friday`
so the installation includes them.

### Existing host

Run `./install --help` to list hosts. Check that the hardware, login and
profiles match this machine. Commit changes to an existing host on `main`
before installing.

## Install the system

**This erases the selected drive.** Use your hostname in place of `friday`.
Before confirming, verify the drive’s **model, serial number and size**.

```sh
./install --host friday
```

Keep the LUKS passphrase. You’ll need it to unlock the drive.

If installation fails, press `l` to view the log.

## First boot

**Don’t restore files to `~/.config`, `~/.local/share` or `~/.local/state`
before first boot.** Stark refuses to mount temporary filesystems over
existing files.

Reboot with Secure Boot **off** and remove the USB as the machine restarts.
Unlock the drive and log in.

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
