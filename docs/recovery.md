# Recovery

> *“Oh, it’s good to be back.”*<br>
> — Tony Stark, *Iron Man 2* (2010)

> [!WARNING]
> **Stop if the system might be hibernated.** Swap may hold the saved
> session. Don’t switch generations, open the pool or recreate swap.
>
> **Never reinstall for recovery.** Installation erases the selected drive.

Use Bash below. If no generation boots or persistent files are missing,
use a [live USB](#live-usb).

## Rollback

If Secure Boot is enabled, choose an entry signed with a trusted key.

- **At startup:** Hold **Space** in systemd-boot and select a working generation.
- **From NixOS:** Save work in persistent directories. Find the entry ID
  with `sudo bootctl list`. Run `sudo bootctl set-oneshot ID` for the next boot only.

**Rollback leaves data and database upgrades in place.** Your checkout
and boot default stay unchanged. Check `sudo journalctl -b -1` and keep
the fallback until you’ve tested a fix.

## Source files

Before pruning, pick a generation from `stark list` or use
`generation=/run/booted-system` for the booted system.

```sh
generation=/nix/var/nix/profiles/system-42-link
cat "$generation/stark-source"
ls -ld "$generation/src"
```

`src` includes tracked edits but no Git history. If the link is broken,
try another generation. Recover `flake.nix` to a persistent directory
and compare it before replacing the current file:

```sh
dest=$(mktemp -d ./stark-recovered.XXXXXXXX) &&
  cp -- "$generation/src/flake.nix" "$dest/" &&
  ls -l "$dest/"
```

## Snapshots

Choose a snapshot from `sudo ls -1 /.snapshots/auto` or `/.snapshots/manual`.
Snapshots cover `/persist`, excluding temporary files and `~/.cache`.

**Personal files:** From a persistent directory, copy the file using its
home-relative path. Compare both copies before replacing anything.

```sh
snapshot=/.snapshots/auto/persist.20261219T1900
dest=$(mktemp -d ./recovered.XXXXXXXX) &&
  sudo cp -a -- "$snapshot$HOME/path/to/notes.md" "$dest/" &&
  ls -l "$dest/"
```

**Service data:** Stage files in a root-only directory (`sudo mktemp -d /persist/recovered.XXXXXXXX`).
Stop the service and back up current data. Restore only affected files
or databases, never all of `/persist`.

## App data

Close the application. **Don’t restore to tmpfs.**

**Interrupted Keep edit:** Wait for any running edit to finish. If
`$XDG_STATE_HOME/stark/keep/editing` exists, **don’t reboot or rebuild yet**.
Stark blocks updates, builds and activation while the marker exists. Copy the entire
`keep` directory, the host’s `persist.json` and any adjacent `.keep-*` files
(displaced versions of the configuration) to safe persistent storage.
Compare the manifests in `pending`, `tmp*/backup`, `previous-*` and
`failed-*` with the declarations, file types and permissions in `persist.json`.
Recover a matching pair: restore the previous backup as `pending` and its
original declarations, or finish declaring the new backup. Preserve any
displaced copy outside the checkout and move `.keep-persist.json` aside
before retrying. A cleared selection has no `pending` directory. Remove
`editing` only after verifying the pair and checking that live data is safe.

**Restore:** Check `stark inspect home --filter pending`. Boot the matching
configuration and run `stark keep --resume --dry-run` to check for conflicts.
After an interruption, leave `.writable-*` files in the pending backup in
place. Run `stark keep --resume` to finish the copy and restore read-only
permissions. Keep skips matching files and refuses unrelated changes.

`stark keep --archive` sets the backup aside without changing the
configuration. It refuses to run while a permission change is unfinished.
Archived, failed and restored copies sit beside `pending`.

**Manual restore:** Verify the destination with `stark inspect home --filter persistent`
and `findmnt -T PATH`. If the path isn’t persistent,
[declare it](storage.md#app-modules) and reboot first.
Back up current data. Restore related secrets alongside
app data, such as a browser profile’s keyring. Skip generated files and links.

## Home Manager backups

1. Look beside the replaced file for `name.backup.1`, `name.backup.2` and so on.
2. Copy the backup to a persistent directory before rebuilding. Temporary backups vanish on reboot.
3. Remove the file from Home Manager’s configuration and run `stark switch`.
4. Restore your copy only if there’s no file or symlink at the original path.

<a id="recover-an-interrupted-prune"></a>

## Interrupted prune

**Wait for `stark prune` to finish.** The `.stark-prune` directory blocks
`stark test`, `stark boot`, `stark switch` and further pruning. Keep its
links until recovery succeeds. They protect generations from garbage collection.

1. Run `cd /nix/var/nix/profiles`, then `sudo ls -la .stark-prune`.
2. Use `readlink` to compare each saved `system-N-link` with the link of
   the same name in the current directory. Skip identical links.
   **Stop on any conflict or unexpected file.**
   Restore only missing links, for example:
   `sudo ln -PT .stark-prune/system-2-link system-2-link`.
3. Check `stark list`, run `sudo ./system/bin/switch-to-configuration boot`
   and verify the default and fallback entries with `sudo bootctl list`
   before rebooting. On failure, keep the saved links.
4. Run `sudo flock -s /nix/var/nix/gc.lock true` to wait for any Nix garbage
   collection to finish. **Only after it succeeds**, remove each verified
   duplicate (e.g. `sudo rm .stark-prune/system-2-link`), then run
   `sudo rmdir .stark-prune`.

## Interrupted installation

If you cancelled before `ERASE`, the installer hasn’t formatted the drive.
Fix the error and retry.

**If formatting may have started, don’t retry.** A bootloader doesn’t
guarantee a working login.

1. Record the last stage, error, model, serial and drive ID. Save live-session
   files to another drive.
2. Don’t reopen an active target. The LUKS UUID may have changed.
   Stop unless you can identify the drive independently. Boot a fresh
   minimal USB for read-only inspection.
3. Stop at any missing partition, volume or account file. Don’t create
   files or initialize storage. Back up accessible data before repairs or reinstallation.

## Live USB

Boot a minimal NixOS USB. If you disable Secure Boot, turn it back on before
booting the installed system. **Run commands in order. Stop on any error.**

### Drive identification

```sh
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
```

Match the model, serial and `crypto_LUKS` UUID to your installation records.
**Stop if the match is uncertain, the drive is in use or the system might be hibernated.**

Run `sudo vgs` before opening LUKS. **Stop if it fails or already lists
`pool`, even if inactive.**

### Read-only unlock

Use the matching `crypto_LUKS` partition’s `PATH` for `LUKS_PARTITION`,
never the whole drive.

```sh
sudo cryptsetup open --readonly LUKS_PARTITION inspect
sudo lvs -o vg_name,lv_name,devices
```

**Continue only if `Devices` for `pool/root` points to `/dev/mapper/inspect`.**

### Inspection

Mount the top-level Btrfs volume read-only with log replay disabled:

```sh
sudo lvchange -ay pool/root
sudo mount --mkdir -o ro,rescue=nologreplay,subvolid=5 /dev/pool/root /mnt/inspect
sudo btrfs subvolume list /mnt/inspect
sudo stat -c '%n %u:%g %a %s' /mnt/inspect/@persist/etc/login
```

Paths below are relative to `/mnt/inspect`. Keep the login hash private.
Replace `HOME_NAME` with the installed home directory name.

| Path | Expected |
| --- | --- |
| `@persist/etc/login` | Nonempty regular file, owner `0:0`, mode `0600` |
| `@persist/etc/machine-id` | 32 lowercase hexadecimal digits |
| `@persist/var/lib/nixos/` | Nonempty `uid-map`, `gid-map` and `auto-subuid-map` files |
| `@persist`, `@nix`, `@tmp`, `@log`, `@cache`, `@snapshots` | Subvolumes, not ordinary directories |
| `@snapshots` | Root-owned, mode `0700` |
| `@cache` | Root-owned, mode `0755` |
| `@persist/home/HOME_NAME` | Login user, mode `0700` |
| `@cache/home/HOME_NAME` and its `.cache` directory | If present, login user, mode `0700` |

For offline source recovery, run `readlink` **without `-f`** on
`@nix/var/nix/profiles/system-N-link`, then on the generation’s `src` link.
Read `/nix/store/…` targets under `/mnt/inspect/@nix/store/…` to avoid
following links into the USB system.

**Back up to another drive before repairs.** Copy personal files, app state
and keys from `@persist`. Check `@cache/home/HOME_NAME/.cache` for offline
app data. Temporary home files are unavailable.

### Unmount

Leave `/mnt/inspect` in every terminal before unmounting:

```sh
sudo umount /mnt/inspect
sudo lvchange -an pool/root pool/swap
sudo cryptsetup close inspect
```
