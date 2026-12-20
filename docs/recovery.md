# Recovery

> *“Oh, it’s good to be back.”*<br>
> — Tony Stark, *Iron Man 2* (2010)

> [!WARNING]
> **Stop if the system might be hibernated.** Swap may hold the saved
> session. Don’t switch generations, open the pool or recreate swap.
>
> **Never run `./install --host` for recovery.** It erases the selected drive.

| Problem | Start here |
| --- | --- |
| The latest generation won’t boot | [Select a working generation](#select-a-working-generation) |
| Every generation fails or boot reports missing persistent files | [Inspect from a live USB](#inspect-from-a-live-usb) |
| The checkout changed or disappeared | [Recover source from a generation](#recover-source-from-a-generation) |
| A file was deleted or overwritten | [Restore files from a snapshot](#restore-files-from-a-snapshot) |
| An app needs its saved data after reinstalling | [Restore application data](#restore-application-data) |
| Home Manager replaced a file | [Find the numbered backup](#restore-a-file-home-manager-replaced) |
| A prune stopped halfway through | [Recover the saved links](#recover-an-interrupted-prune) |

Run the command blocks in Bash.

## Select a working generation

With Secure Boot enabled, choose an entry signed with a trusted key.

- **At startup:** Hold **Space** as systemd-boot starts and select a working generation.
- **From NixOS:** [Save temporary files](storage.md#before-rebooting). Find
  the entry ID with `sudo bootctl list`, then run `sudo bootctl set-oneshot ID`
  to select it for the next boot only.

After rebooting, run `stark list` and [check the previous boot’s logs](maintenance.md#read-previous-logs).
Booting an older generation changes `booted` but leaves the system profile
(`profile`), checkout, `/home` and `/persist` in place. Keep the working entry
until you’ve tested a fix.

## Recover source from a generation

**Recover files before pruning the generation.** Run `stark list` and
replace `42` below with its number, or use `generation=/run/booted-system`
for the system you booted. You don’t need a checkout.

```sh
generation=/nix/var/nix/profiles/system-42-link
cat "$generation/stark-source"
ls -ld "$generation/src"
```

`stark-source` identifies the revision or source. `src` points to the
read-only flake tree Nix evaluated, including edits to tracked files but
no Git history. For an installation, that’s local `main` plus any new host
files. If `src` is missing or broken, try another generation or a backup.

Copy the file into a new directory:

```sh
dest=$(mktemp -d "$HOME/stark-recovered.XXXXXXXX") &&
  cp -- "$generation/src/flake.nix" "$dest/" &&
  ls -l "$dest/"
```

Compare the copy with your checkout before applying edits. For a broken boot,
review the host files and `.tack/` pins from the same generation before
[rebuilding](maintenance.md#rebuild).

## Restore files from a snapshot

Run `sudo ls -1 /.snapshots/auto` and pick a timestamp before the change.
For [manual snapshots](storage.md#local-snapshots), look in `/.snapshots/manual`.

| Data | Path inside `/.snapshots/auto` |
| --- | --- |
| Personal files | `home.*/<user>/` |
| Declared app data | `persist.*/home/<user>/` followed by the path relative to `~` |
| Service data | `persist.*/` followed by the service’s path |

Neither snapshot contains undeclared files on tmpfs or `~/.cache`.

**Personal files:** Copy into a new directory first. Replace the snapshot
name and relative path below, then compare the copy with your current file
before replacing it.

```sh
snapshot=/.snapshots/auto/home.20261219T1900
dest=$(mktemp -d "$HOME/recovered.XXXXXXXX") &&
  sudo cp -a -- "$snapshot/$USER/Documents/notes.md" "$dest/" &&
  ls -l "$dest/"
```

**App data:** [Check the destination mount](#restore-application-data)
before copying files back.

**Service data:** Stage the copy in a root-only directory created with
`sudo mktemp -d /persist/recovered.XXXXXXXX`. Stop the service and back up
its current data before replacing anything. Restore only the affected files
or database, never all of `/persist`.

## Restore application data

After [first boot](installation.md#first-boot), stop the app. Check
`stark inspect persist` for the declaration and `findmnt -T PATH` for
the live mount. If the destination is on tmpfs, keep the backup elsewhere
until you [declare the path and reboot](storage.md#declare-application-state).

Back up any current data before replacing it. Restore the app’s data and
its secrets together, such as a browser profile and its keyring. Skip
generated files and links.

## Restore a file Home Manager replaced

1. Look beside the file for `name.backup.1`, `name.backup.2` and so on.
2. Copy the backup to a personal folder such as `~/Documents` before
   rebuilding. Backups on [temporary filesystems](storage.md#what-survives-a-reboot)
   disappear on reboot.
3. Remove the file from the Home Manager configuration and [rebuild](maintenance.md#rebuild).
4. Restore the copy only if there’s no file or symlink at the original path.

## Inspect from a live USB

Boot a minimal NixOS USB. Get [Python or Disko](#optional-recovery-tools)
while online if needed, then go offline. **Run the commands in order.
Stop on any error.**

### Identify the drive

```sh
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
```

Match the model, serial number and `crypto_LUKS` partition UUID against
the [details saved on first boot](installation.md#first-boot). **Stop if the
match is uncertain, the drive is in use or the system might be hibernated.**

Run `sudo vgs` before opening LUKS. **Stop if it fails or lists `pool`,
even if inactive.** Stark’s encrypted partition contains a group of that name.

### Open the encrypted partition read-only

Replace `LUKS_PARTITION` with the matching `crypto_LUKS` partition’s `PATH`.
Don’t use the whole drive.

```sh
sudo cryptsetup open --readonly LUKS_PARTITION inspect
sudo lvs -o vg_name,lv_name,devices
```

Find the row with `VG` = `pool` and `LV` = `root`. **Continue only if
`Devices` on that row points to `/dev/mapper/inspect`.**

### Inspect and back up files

Mount the top-level Btrfs volume read-only with log replay disabled:

```sh
sudo lvchange -ay pool/root
sudo mount --mkdir -o ro,rescue=nologreplay,subvolid=5 /dev/pool/root /mnt/inspect
sudo btrfs subvolume list /mnt/inspect
sudo cat /mnt/inspect/@persist/.required
```

Check these paths relative to `/mnt/inspect`. **Don’t remove entries from
`.required` to bypass boot checks.**

| Path | Expected |
| --- | --- |
| `@persist/.required` | Every listed path exists under `@persist` as a nonempty regular file. |
| [All seven subvolumes](storage.md#disk-layout) | Each appears in the subvolume list. An ordinary directory won’t work. |
| `@snapshots` | Root-owned, mode `0700` |
| `@cache` | Root-owned, mode `0755` |
| `@cache/users/<user>` | Same owner as `@home/<user>`, mode `0700` |

For a saved generation, use `readlink` **without `-f`** on
`@nix/var/nix/profiles/system-N-link`, then on the generation’s `src` link.
For each absolute `/nix/store/…` target, look under `/mnt/inspect/@nix/store/…`.
Following the links directly would use the USB system’s store.

**Copy important files to another drive before attempting repairs.**
Back up personal files from `@home/<user>`, declared app data from
`@persist/home/<user>` and any service data and keys from `@persist`.
The `.config`, `.local/share` and `.local/state` directories under
`@home/<user>` are normally empty offline.

### Close the pool

Leave `/mnt/inspect` in every terminal before unmounting:

```sh
sudo umount /mnt/inspect
sudo lvchange -an pool/root pool/swap
sudo cryptsetup close inspect
```

## Optional recovery tools

For Python and Disko, run this from the repository while still online:

```sh
nix --extra-experimental-features 'nix-command flakes' shell .#recovery
```

## Recover an interrupted prune

**Stop if a prune is still running.** Let it finish. Otherwise, keep the saved
links in `.stark-prune` until recovery succeeds. They protect the generations
from garbage collection.

1. Run `cd /nix/var/nix/profiles`, then `sudo ls -la .stark-prune`.
2. Use `readlink` to compare each saved `system-N-link` with the link of
   the same name in the current directory. Skip identical links. **Stop on
   any conflict or unexpected file.** Restore only missing links, for example:
   `sudo ln -PT .stark-prune/system-2-link system-2-link`.
3. Check `stark list`, run `sudo ./system/bin/switch-to-configuration boot`
   and verify the default and fallback entries with `sudo bootctl list`
   before rebooting. On failure, keep the saved links.
4. Run `sudo flock -s /nix/var/nix/gc.lock true` to wait for any Nix garbage
   collection to finish. **Only after it succeeds**, remove each verified
   duplicate (e.g. `sudo rm .stark-prune/system-2-link`), then run
   `sudo rmdir .stark-prune`.
