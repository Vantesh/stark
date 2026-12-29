# Install Stark

> [!WARNING]
> **The installer erases the entire drive**, including snapshots and TPM
> unlock tokens. Verify your backup on another drive first. Include
> `/var/lib/sbctl` and `/var/lib/nix-secrets/key.txt` if present.

Use `stark boot` to update an existing system. Reinstalling from a saved
host restores only its configuration.

## Requirements

- A standalone drive with a persistent ID. Never select a member of an array,
  LVM group or ZFS pool.
- 52 GiB (5 GiB EFI + 47 GiB system) plus swap. Leave room for builds.
- Swap matches RAM rounded up to whole GiB, capped at 8 GiB unless you enable
  hibernation. With 32 GiB RAM, allow 60 GiB total or 84 GiB for hibernation.

Disconnect unrelated drives and all ZFS volumes. Disko can disable ZFS swap.
Every visible Btrfs filesystem must be on a single device.

1. Boot the [minimal x86-64 NixOS USB](https://nixos.org/download/) in UEFI mode with Secure Boot off.
2. Connect to the internet (`nmtui` for Wi-Fi).
3. Leave the target unmounted and locked if encrypted. Keep `pool` and `cryptroot` free.

## Names

Replace `friday` and `tony` in examples with your hostname and login.
All hosts share the login in `identity.nix`.

- **Hostname:** 1–63 lowercase letters, digits or hyphens. Start with a letter. No trailing hyphen.
- **Login:** 1–31 lowercase letters, digits, underscores or hyphens. Start with a letter or underscore. `root` is reserved.

## Installer

Run as the live user with passwordless sudo. LocalSend opens TCP and UDP
port 53317 on all networks. Atuin records shell history and agent threads.
To change those defaults or use your own identity, [use a checkout](#local-checkout).

### Quick install

```sh
nix --experimental-features 'nix-command flakes' run github:Vantesh/stark
```

Choose **Configuration → New machine**, enter a hostname and select desktop
or headless. Enable hibernation here if needed. This uses the author’s login
and Git identity from `main`.

Use the arrow keys and Enter to select, Esc to go back, F2 for logs and
Ctrl+Q to quit before formatting. For serial consoles, append `-- --plain`
to the command above.

### Local checkout

For a reinstall, clone the repository with your saved host on `main`.

```sh
export NIX_CONFIG="experimental-features = nix-command flakes"
git clone --branch main https://github.com/Vantesh/stark.git stark
cd stark
```

**Saved host:** Check the login, UID, hardware and disk layout in `identity.nix`
and `hosts/friday/`. Skip `--generate`.

**New host:** Edit `identity.nix` and commit it to local `main` before generating the host:

```sh
nix run . -- --local . --generate friday
```

Edit `hosts/friday/default.nix`. Keep `./hardware.nix`, `../../modules/system`,
`../../modules/cli`, `stark.diskId` and the original `system.stateVersion`.

| Option | Change |
| --- | --- |
| Headless | Remove `../../modules/desktop` |
| Disable LocalSend | `disabledModules = [ ../../modules/desktop/localsend.nix ];` |
| Disable Atuin | `disabledModules = [ ../../modules/cli/atuin.nix ];` |
| Hibernation | `systemd.sleep.settings.Sleep.AllowHibernation = true;` (rebuilds won’t resize swap) |

The installer reads local `main` plus the new host directory. Run
`git add -N PATH` for extra files there. The installer already marks generated
files for Git. Commit all other edits, including saved host changes, to `main`.

```sh
nix run . -- --local . --host friday
```

## Drive

1. Choose **Storage** and select a whole drive.
2. Choose **Review installation**. Check the login, hostname, drive ID,
   model, serial, size and partitions. If the drive identity, partition layout
   or filesystem signatures change before formatting, select the drive again.
3. Set the login password (also used for `sudo`) and LUKS passphrase.
   You’ll need the passphrase at boot.
4. **Type `ERASE` only if everything matches.** In `--plain` mode the
   passphrase prompt comes after this step.
5. Wait for **Installation complete**. The bootloader can appear before the
   installer saves the checkout and login.

If formatting may have started, **don’t retry**. See [Interrupted installation](recovery.md#interrupted-installation).

## First boot

Run `sudo reboot`, remove the USB and leave Secure Boot off. Unlock LUKS
and log in. On the desktop, `Super+Return` opens a terminal.

```sh
systemctl --failed
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
stark inspect home --filter persistent
```

Record the model, serial and `crypto_LUKS` UUID of `cryptroot`’s parent on
another device. Save work in the listed durable directories.

### New host

Check [your Git identity](configuration.md#git) and staged files. If you
used the upstream identity, set your own in `identity.nix` and rebuild first.

```sh
cd "$NH_OS_FLAKE"
git var GIT_AUTHOR_IDENT
git status
git diff --cached
git commit -m "feat(hosts): add friday"
```

Check `git remote -v` before pushing to your repository. Otherwise back up
the checkout on a separate drive.

### Reinstall

**Restore keys before the next deployment.** Only the first generation
skips secret decryption and boot signing.

- **Secrets:** [Restore the original age key](security.md#host-key).
- **Lanzaboote:** [Restore signing keys and verify boot entries](security.md#secure-boot). Re-enroll TPM2 after verifying Secure Boot.
- **App data:** Close apps and back up new files. Check `findmnt -T PATH`
  before restoring. Never restore to tmpfs. Restore profiles and keyrings together.

Run `stark build`. Check decryption and boot signatures separately.
