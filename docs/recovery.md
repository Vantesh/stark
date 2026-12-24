# Recovery

> *“Oh, it’s good to be back.”*<br>
> — Tony Stark, *Iron Man 2* (2010)

> [!WARNING]
> **Stop if the system might be hibernated.** Swap may hold the saved
> session. Don’t switch generations, open the pool or recreate swap.
>
> **Never reinstall for recovery.** Installation erases the selected drive.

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

Booting an older generation **doesn’t roll back data**, including database
upgrades. The checkout and default generation stay unchanged.
[Check the previous boot’s logs](maintenance.md#read-previous-logs) and
keep the working entry until you’ve tested a fix.

## Recover source from a generation

Before pruning, choose a generation from `stark list` (here, `42`), or use
`generation=/run/booted-system` for the system you booted. No checkout is needed.

```sh
generation=/nix/var/nix/profiles/system-42-link
cat "$generation/stark-source"
ls -ld "$generation/src"
```

`src` contains the build’s source, including tracked edits but no Git
history. If the link is broken, try another generation. Recover a copy
and compare it before replacing anything:

```sh
dest=$(mktemp -d "$HOME/Documents/stark-recovered.XXXXXXXX") &&
  cp -- "$generation/src/flake.nix" "$dest/" &&
  ls -l "$dest/"
```

## Restore files from a snapshot

Run `sudo ls -1 /.snapshots/auto` and pick a timestamp before the change.
For [manual snapshots](storage.md#local-snapshots), look in `/.snapshots/manual`.

Each `persist.*` snapshot mirrors `/persist`. Look under `home/<user>/`
for personal files and declared app data. Temporary files and `~/.cache`
aren’t included.

**Personal files:** Substitute the snapshot name and file path. Compare
the recovered copy with the current file before replacing it.

```sh
snapshot=/.snapshots/auto/persist.20261219T1900
dest=$(mktemp -d "$HOME/Documents/recovered.XXXXXXXX") &&
  sudo cp -a -- "$snapshot/home/$USER/Documents/notes.md" "$dest/" &&
  ls -l "$dest/"
```

**App data:** [Check the destination mount](#restore-application-data)
before copying files back.

**Service data:** Stage the copy in a root-only directory created with
`sudo mktemp -d /persist/recovered.XXXXXXXX`. Stop the service and back up
its current data before replacing anything. Restore only the affected files
or database, never all of `/persist`.

## Restore application data

Close the app. Use `stark inspect persist` and `findmnt -T PATH` to confirm
the destination is mounted from the expected persistent storage. If it’s on
tmpfs, keep the backup elsewhere until you [declare the path and reboot](storage.md#declare-application-state).

**[Stark Keep](storage.md#keep-application-data):** Run `stark keep --resume`.
After an interruption, compare contents and permissions with the backup at
`$XDG_STATE_HOME/stark/keep/pending` (normally `~/.local/state/stark/keep/pending`).
Resolve conflicts, then retry; matching files are skipped. To keep the backup
without restoring it or changing the configuration, run `stark keep --archive`.
Archived, failed and restored copies sit beside `pending`.

**Manual restore:** Back up current data first. Restore related secrets
with the app data, such as a keyring with a browser profile. Skip generated
files and links.

## Restore a file Home Manager replaced

1. Look beside the file for `name.backup.1`, `name.backup.2` and so on.
2. Copy the backup to a personal folder such as `~/Documents` before
   rebuilding. Backups on [temporary filesystems](storage.md#what-survives-a-reboot)
   disappear on reboot.
3. Remove the file from the Home Manager configuration and [rebuild](maintenance.md#rebuild).
4. Restore the copy only if there’s no file or symlink at the original path.

## Inspect from a live USB

Boot a minimal NixOS USB. If you temporarily disable Secure Boot, restore
it before booting the installed system. **Run the commands in order.
Stop on any error.**

### Identify the drive

```sh
lsblk -o NAME,PATH,MODEL,SERIAL,SIZE,FSTYPE,UUID,MOUNTPOINTS
```

Match the model, serial number and `crypto_LUKS` partition UUID against
the [details saved on first boot](installation.md#first-boot). **Stop if the
match is uncertain, the drive is in use or the system might be hibernated.**

Run `sudo vgs` before opening LUKS. **Stop if it fails or already lists
`pool`, even if inactive.** That name must be free for the drive you’re recovering.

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
sudo stat -c '%n %u:%g %a %s' /mnt/inspect/@persist/etc/login
```

Check these paths relative to `/mnt/inspect`. Keep the login hash private.

| Path | Expected |
| --- | --- |
| `@persist/etc/login` | Nonempty regular file, owner `0:0`, mode `0600` |
| `@persist/etc/machine-id` | 32 lowercase hexadecimal digits |
| `@persist/var/lib/nixos/` | Nonempty `uid-map`, `gid-map` and `auto-subuid-map` files |
| [All six subvolumes](storage.md#disk-layout) | Each appears in the subvolume list. An ordinary directory won’t work. |
| `@snapshots` | Root-owned, mode `0700` |
| `@cache` | Root-owned, mode `0755` |
| `@persist/home/<user>` | Owned by the login user, mode `0700` |
| `@cache/home/<user>` and its `.cache` directory | If present, owned by the login user, mode `0700` |

For offline source recovery, run `readlink` **without `-f`** on
`@nix/var/nix/profiles/system-N-link`, then on the generation’s `src` link.
Read `/nix/store/…` targets under `/mnt/inspect/@nix/store/…` to avoid
following links into the USB system.

**Copy important files to another drive before attempting repairs.**
Personal files, app state and keys are under `@persist`. Offline app data
can also be in `@cache/home/<user>/.cache`. The temporary home is unavailable offline.

### Close the pool

Leave `/mnt/inspect` in every terminal before unmounting:

```sh
sudo umount /mnt/inspect
sudo lvchange -an pool/root pool/swap
sudo cryptsetup close inspect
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
