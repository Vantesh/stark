# Storage and persistence

With [`profiles.storage`](../../profiles/storage.nix), a new folder under
`~/Projects` survives a reboot automatically. A new folder under
`~/.local/share` needs a [persistence declaration](#declare-application-state).
Without this profile, [your own mounts](architecture.md#profiles) determine
what survives.

## Disk layout

The [installer](install.md) creates an unencrypted EFI partition at
`/boot` and a LUKS2 partition containing the LVM pool `pool`. The pool
holds `/dev/pool/swap` and the Btrfs volume `/dev/pool/root`. Both
partition labels depend on the [hostname](hosts.md#hostnames-and-partition-labels).

Despite its name, `/dev/pool/root` isn't mounted at `/`. The system
starts with a fresh `/`, `/tmp` and `/run` on every boot.

Seven Btrfs subvolumes keep data on disk:

| Mount | Subvolume | Contents |
| --- | --- | --- |
| `/home` | `@home` | Personal files and projects |
| `/persist` | `@persist` | Accounts, machine ID, keys and declared service and app data |
| `/nix` | `@nix` | Nix store and system generations |
| `/var/tmp` | `@tmp` | [Temporary work](#choose-a-work-directory) |
| `/var/log` | `@log` | [Logs from previous boots](maintenance.md#read-previous-logs) |
| `/var/cache` | `@cache` | System caches and the user’s `~/.cache` |
| `/.snapshots` | `@snapshots` | [Local snapshots](#local-snapshots), accessible only to root |

Before restoring accounts, Stark checks all seven mounts against the
encrypted pool and verifies the files listed in `/persist/.required`.
Even an optional file becomes required once Stark records it there.
If a check fails, [inspect the drive from USB](recovery.md#inspect-from-a-live-usb).

## What survives a reboot

**`~/.config`, `~/.local/share` and `~/.local/state` reset on reboot.**
Undeclared files there never reach snapshots, including credentials written
by development shells. Run `stark inspect home` as your user to see how the
active policy treats each path.

| Label | What happens on reboot |
| --- | --- |
| `personal` | `/home` keeps the path, e.g. `~/.ssh`. |
| `generated` | Home Manager recreates links to the Nix store. |
| `durable` | Preservation mounts declared data from `/persist/home/<user>`. |
| `disposable` | Files disappear. Copy anything you need to a personal folder first. |
| `cache` | `@cache` keeps `~/.cache` outside snapshots. |
| `link`, `unreadable` | Inspect manually. |

**Don’t clear `/var/cache` wholesale.** `/var/cache/users/<user>` and
`~/.cache` refer to the same files. Deleting them can remove offline
app data that snapshots don’t cover.

## Declare application state

**Stop the app and back up its data outside the temporary directories
first.** Declaring a path doesn’t move existing files.

In the app’s Home Manager module, replace `NAME` with the directory it
writes to:

```nix
persist.directories = [ "${config.xdg.dataHome}/NAME" ];
```

Persist the directory if the app replaces files by renaming them. Use
`persist.files` for a file it updates in place. Both [options](../../modules/system/homeState.nix)
take non-overlapping absolute paths below the three temporary directories.
Neither changes a host without `profiles.storage`.

Run `stark boot` and reboot. Check `findmnt -T ~/.local/share/NAME`
before [restoring the data](recovery.md#restore-application-data).
`~/.local/share/NAME` and `/persist/home/<user>/.local/share/NAME` now
refer to the same files. `~/.local/state/NAME` still resets on reboot.

## Before rebooting

Copy files you need from temporary filesystems to a folder such as `~/Documents`.

| Command | What to look for |
| --- | --- |
| `stark inspect home` | [Files marked `disposable`](#what-survives-a-reboot). Run as your user. |
| `stark inspect root` | Regular files on `/`, including boot-generated files. Check `/tmp` and other mounts separately. |
| `stark inspect root --include-saved` | Also show mutable files Stark saves, such as `/etc/passwd`. |
| `stark inspect persist` | Required mounts, accounts, keys, metadata and declared service and home paths. |

`stark inspect home` reads the active policy. Check the live mount with
`findmnt -T PATH`, especially after changing a declaration.

### Find leftover data

To find saved data after disabling an app, run `stark inspect stale`.
It lists unclaimed paths under `/persist` without deleting them.
**Unclaimed doesn’t mean safe to delete.**

## Local snapshots

[Restore individual files](recovery.md#restore-files-from-a-snapshot) from
`/.snapshots/auto`. Keep a backup on another drive: losing the disk takes
the snapshots with it.

Every hour, [btrbk](../../modules/system/storage/snapshots.nix) takes separate
read-only snapshots of `/home` and `/persist`. For each source it keeps
the latest snapshot and the first in each of the last three hours, seven
days and two weeks, including the current period. Periods overlap and
missed runs leave gaps.

To keep a snapshot outside automatic pruning:

```sh
sudo btrfs subvolume snapshot -r /home /.snapshots/manual/home-before-cleanup
```

Check the schedule, failures and disk usage:

```sh
systemctl list-timers stark-snapshots.timer
sudo journalctl -u stark-snapshots.service
sudo btrfs filesystem usage /.snapshots
sudo btrfs filesystem du -s /.snapshots/auto
```

Retention limits age, not disk usage. `usage` covers the whole pool.
The exclusive column in `du` excludes blocks shared with other snapshots
or live files.

## Choose a work directory

For builds that may exceed `/tmp` (4 GiB) or `/` (2 GiB), point `TMPDIR`
at a private directory under `/var/tmp`. Cleanup removes idle files after
30 days there and 3 days in `/tmp`. Only `/var/tmp` survives a reboot.

### Agent workspaces and caches

To give a tool the [agents profile’s](../../profiles/agents.nix) workspace
and a private scratch session, run [`agent-run <command>`](../../modules/agents/workspace.nix).

| Work | Location |
| --- | --- |
| Workspaces and assets to keep | `$AGENT_DATA_HOME` (`~/.local/share/agents`) |
| Private state | `$AGENT_STATE_HOME` (`~/.local/state/agents`) |
| Reusable builds | `$AGENT_BUILD_HOME` (`~/.cache/agents/builds`) |
| Temporary files | `$TMPDIR` under `~/.cache/agents/scratch` |

Scratch files expire after 14 idle days. Cleanup skips locked sessions.

### Nix builds

Give a build its own `--out-link` in the project to keep it through garbage
collection. Nix optimizes the store weekly and removes unused builds on Sundays.

## Swap and hibernation

For hibernation, set `systemd.sleep.settings.Sleep.AllowHibernation = true;`
in `hosts/HOSTNAME/default.nix` **before installing**. The installer sizes
swap to RAM rounded up to a whole GiB. Without hibernation it caps swap at 8 GiB.

**Rebuilds don’t resize swap.** After adding RAM or before enabling hibernation
on an existing host, check `lsblk /dev/pool/swap`. The original size is in
`/persist/installation.json`.
