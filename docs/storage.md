# Storage and persistence

With [`profiles.storage`](../profiles/storage.nix), **home resets on reboot**.
`~/Projects/demo` survives. `~/demo` does not.

## Disk layout

`/boot` is unencrypted. The LUKS2 partition holds swap (`/dev/pool/swap`)
and the Btrfs filesystem (`/dev/pool/root`). Both partition labels depend
on the [hostname](configuration.md#hostnames-and-partition-labels).

`/home` and `/tmp` share the root tmpfs. Its default limit is half of RAM.
Unpersisted files there and in `/run` disappear on reboot.
These six Btrfs subvolumes stay on disk:

| Mount | Subvolume | Contents |
| --- | --- | --- |
| `/persist` | `@persist` | Personal folders, Trash, login hash, ID allocations, machine ID, keys and declared service and app data |
| `/nix` | `@nix` | Nix store and system generations |
| `/var/tmp` | `@tmp` | [Temporary work](#choose-a-work-directory) |
| `/var/log` | `@log` | [Logs from previous boots](maintenance.md#read-previous-logs) |
| `/var/cache` | `@cache` | System caches and the user’s `~/.cache` |
| `/.snapshots` | `@snapshots` | [Local snapshots](#local-snapshots), accessible only to root |

Keep the login home at `/home/<user>` with mode `0700`. If startup stops
on a mount, ownership or missing file check, [inspect the drive from USB](recovery.md#inspect-from-a-live-usb).

## What survives a reboot

NixOS recreates accounts and groups from your configuration using the ID
allocations in `/var/lib/nixos`. Declare group membership in Nix. Use
[`passwd`](configuration.md#installation-identity) to change the login
password. Its hash is stored in `/persist/etc/login`, readable only by root.

Keep personal folders such as `Downloads` and `Projects` at their default
locations. They survive along with `~/.ssh`, declared app data and `~/.cache`.
Other files in home disappear unless they’re recreated at login or boot.

`~/Projects` and `$XDG_PROJECTS_DIR` show the same files. Use the XDG
paths for Trash and moves between personal folders without copying.

In `stark`, press `Tab` to switch between **Clears on reboot** and
**Persists**. If **Unverified** appears, run `stark inspect`.

| Label | What happens on reboot |
| --- | --- |
| `generated` | Home Manager or Noctalia recreates the file or link. |
| `durable` | Saved under `/persist` and included in snapshots. |
| `disposable` | Deleted. Save a copy before rebooting. |
| `cache` | Kept outside snapshots. |
| `link`, `unreadable`, `unverified` | Inspect manually. |

Save any `kdeglobals` preferences manually. The desktop also writes to this
file; Keep won’t accept it and it resets on reboot.

**Don’t clear `/var/cache` wholesale.** It includes `~/.cache`, which may
hold offline app data that snapshots don’t cover.

## Keep application data

Keep accepts unmanaged paths under `~/.config`, `~/.local/share` and
`~/.local/state` for the host’s `stark.user`. Each part of the selected path
may contain only ASCII letters, digits, `.`, `_`, `+` and `-`. Keep rejects
symlinks in the path or anywhere inside a selected directory. Back up
unsupported data manually before rebooting.

Keep won’t reuse an existing path under `/persist`.
If `hosts/<host>/persist.json` is missing, create
it with `{"directories":{},"files":{}}` and add it to Git first.

1. Close the app. In **Clears on reboot**, select paths with `Space` and
   press `Enter` to review. Or run `stark keep .local/share/luciole/scripts`
   to save file manager scripts. Add `--dry-run` to preview.
2. Confirm the backup and the changes to `persist.json`. Keep the app closed:
   changes made after the backup won’t be restored.
3. Review `persist.json`, run `stark boot` and reboot. Commit the file
   to keep the policy across checkouts.
4. Before opening the app, press `R` in **Persistence** or run `stark keep --resume`.
   Confirm the restore. If it stops, [recover from the retained backup](recovery.md#restore-application-data).

## Declare application state

**Stop the app and back up its data outside the temporary directories
first.** Declaring a path doesn’t move existing files.

Declare the directory the app writes to in its Home Manager module:

```nix
persist.directories = [ "${config.xdg.dataHome}/NAME" ];
```

Persist the directory if the app replaces files by renaming them. Use
`persist.files` for a file it updates in place. Both [options](../modules/system/homeState.nix)
take non-overlapping absolute paths below `~/.config`, `~/.local/share`
or `~/.local/state`.
Neither changes a host without `profiles.storage`.

Run `stark boot` and reboot. Check `findmnt -T ~/.local/share/NAME`
before [restoring the data](recovery.md#restore-application-data).

## Before rebooting

Copy files you need from temporary filesystems to a folder such as `~/Documents`.

| Command | What to look for |
| --- | --- |
| `stark inspect home --filter clears` | Files that reset on reboot. Run as your user. |
| `stark inspect home --filter persistent` | Verified personal folders, app data and caches. |
| `stark inspect root` | Regular files on `/`, including boot-generated files. Check `/home`, `/tmp` and other mounts separately. |
| `stark inspect persist` | Required mounts, login hash path, keys and declared service and home paths. |
| `stark inspect stale` | Unclaimed data under `/persist`. **Unclaimed doesn’t mean safe to delete.** |

Use `findmnt -T PATH` to investigate a mount mismatch.

## Local snapshots

[Restore files](recovery.md#restore-files-from-a-snapshot) from hourly snapshots
of `/persist`. Keep a backup on another drive: snapshots can’t protect against disk loss.
Automatic pruning keeps the latest snapshot and the first in each of the last three
hours, seven days and two weeks, including the current period. Missed runs leave gaps;
retention doesn’t limit disk usage.

To keep a snapshot outside automatic pruning:

```sh
sudo btrfs subvolume snapshot -r /persist /.snapshots/manual/persist-before-cleanup
```

Check the schedule, failures and disk usage:

```sh
systemctl list-timers stark-snapshots.timer
sudo journalctl -u stark-snapshots.service
sudo btrfs filesystem usage /.snapshots
sudo btrfs filesystem du -s /.snapshots/auto
```

## Choose a work directory

For large builds, point `TMPDIR` at a private directory under `/var/tmp`.
It uses disk space and survives reboots. Systemd cleans up idle files
after 30 days there and 10 days in `/tmp`.

### Nix builds

Give a build its own `--out-link` in the project to keep it through garbage
collection. Automatic garbage collection runs on Sundays.

## Swap and hibernation

For hibernation, set `systemd.sleep.settings.Sleep.AllowHibernation = true;`
in `hosts/HOSTNAME/default.nix` **before installing**. The installer sizes
swap to RAM rounded up to a whole GiB. Without hibernation it caps swap at 8 GiB.

**Rebuilds don’t resize swap.** After adding RAM or before enabling hibernation
on an existing host, check the current size with `lsblk /dev/pool/swap`.
