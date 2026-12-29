# Storage

## Persistence

`/` resets at boot. Run `stark inspect home --filter persistent` as your user
and save work in `durable` paths. This checks current mounts. A different
generation may use different rules. Check `sudo bootctl list` for the next
boot entry, including any EFI override.

Filters for `stark inspect home --filter NAME`:

| Filter | What to check |
| --- | --- |
| `clears` | `disposable` files disappear on reboot |
| `persistent` | `durable` data lives under `/persist` and gets snapshots. `cache` survives without snapshots. |
| `pending` | Backups waiting for activation or restore |
| `generated` | Managed links and generated files. Read-only in Stark. |
| `unverified` | Inspect links, unreadable paths and unexpected mounts manually |

Save custom `kdeglobals` preferences separately. `stark keep` can’t separate them from Noctalia colors.

## `stark keep`

**Keep the app closed until you finish restoring.** Changes after the backup
will be lost. `stark keep` accepts unmanaged paths under `~/.config`,
`~/.local/share` and `~/.local/state`.

- Use only ASCII letters, digits, `.`, `_`, `+` and `-` in each path component.
- `stark keep` rejects existing destinations under `/persist`, symlinks
  anywhere along or inside the selected path, and hard-linked files.
- Back up unsupported data before rebooting.

### Host file

The installer creates `hosts/NAME/persist.json`. **Keep existing entries.**
Only if the file is missing, create it with these contents and run
`git add hosts/NAME/persist.json`:

```json
{"directories":{},"files":{}}
```

### Backup

Run `stark` and open **Files → Temporary**:

| Key | Action |
| --- | --- |
| `Space` | Add `[+]` or drop `[-]` a choice |
| `Enter` twice | Review, then save. `Esc` in the review returns to editing. |
| `x` | Clear all choices, including hidden results. Review and save to apply. |
| `Esc` in the unfiltered list | Undo unsaved edits |

Saved choices `[x]` stay in **Pending** through reboot and move to **Kept**
after a successful restore. Dropping a choice before reboot leaves the
original in place until reboot. **Kept** files are unaffected.

Or preview permissions and back up from the shell:

```sh
stark keep --dry-run .local/share/luciole/scripts
stark keep .local/share/luciole/scripts
```

### Restore

1. Review and commit `persist.json`. It contains paths and permissions, not file contents.
2. Run `stark boot`. Repeat if you edit the choices after building.
3. Save temporary work and reboot.
4. Before opening the app, press `R` in **Files** or run `stark keep --resume`. Confirm the restore to verified mounts.

Earlier backups remain beside `pending` as `previous-*`. If interrupted,
[check the backup](recovery.md#app-data) before retrying.

## Removing paths

1. Close the app and back up the path.
2. Remove its entry from `directories` or `files` in `persist.json`. Keep both JSON objects.
3. Run `stark boot` and reboot. Use `stark inspect stale` to find the old copy under `/persist`.
4. Compare with the backup before deleting anything. To undo, restore the entry and original mode, rebuild and reboot before reopening the app.

## App modules

**Close the app and back up its data first.** A new mount hides existing
files without moving them. Put the rule in the app’s NixOS module to apply
it on every host that imports the app:

```nix
{ config, identity, ... }:
{
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    { directory = "${config.lib.stark.xdg.dataHome}/luciole/scripts"; mode = "0700"; }
  ];
}
```

Use `directories` if the app replaces files by renaming them.
Use `files` for in-place updates. Keep the default bind mounts. Stark rejects
symlink-backed home state. Both need `modules/system/storage` and non-overlapping
home-relative paths under `~/.config`, `~/.local/share` or `~/.local/state`.

If moving the rule from `persist.json`, remove the old entry in the same
change and preserve its mode. Run `stark boot` and reboot. Restore missing
files only after `findmnt -T ~/.local/share/luciole/scripts` confirms
the expected persistent mount.

## Snapshots

Stark snapshots `/persist` hourly. It keeps the latest snapshot and the first
in each of the last three hours, seven days and two weeks, including the current
period. Missed runs leave gaps. There’s no size cap. **Back up to another drive.**

Create a read-only snapshot outside automatic pruning:

```sh
sudo btrfs subvolume snapshot -r /persist /.snapshots/manual/persist-before-cleanup
```

Schedule, failures and disk usage:

```sh
systemctl list-timers stark-snapshots.timer
sudo journalctl -u stark-snapshots.service
sudo btrfs filesystem usage /.snapshots
sudo btrfs filesystem du -s /.snapshots/auto
```

## Disk layout

`/boot` is unencrypted. LUKS2 protects LVM group `pool`, including swap and
hibernation data. `/dev/pool/root` holds the Btrfs subvolumes below.

| Mount | Subvolume | Contents |
| --- | --- | --- |
| `/persist` | `@persist` | Personal folders, Trash, login hash, IDs, keys and declared service and app data |
| `/nix` | `@nix` | Nix store and system generations |
| `/var/tmp` | `@tmp` | Temporary work |
| `/var/log` | `@log` | System logs |
| `/var/cache` | `@cache` | System caches and `~/.cache` |
| `/.snapshots` | `@snapshots` | Root-only local snapshots |

**Don’t wipe `/var/cache`**: apps may store offline data there.

## Build space

`/home` and `/tmp` share the root tmpfs. For large jobs, point `TMPDIR`
at a private directory under `/var/tmp` if the tool supports it. It survives
reboots but gets periodic cleanup. Use a dedicated `--out-link` to keep
Nix build results through garbage collection.

## Hibernation

`/dev/pool/swap` is also the resume device. Setting
`systemd.sleep.settings.Sleep.AllowHibernation = true;` before installation
removes the 8 GiB cap on swap sizing.

**Rebuilds don’t resize swap.** On an existing host, check `lsblk /dev/pool/swap`
after adding RAM or before enabling hibernation.
