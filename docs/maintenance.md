# Maintenance

> *“How’d you solve the icing problem?”*<br>
> — Tony Stark, *Iron Man* (2008)

Keep a regular Git clone at `~/Projects/stark`; linked worktrees aren’t
supported. Run the installed `stark` from any directory. If you use the
standalone CLI instead, set `NH_OS_FLAKE` to the clone for checkout commands.

## Inspect the system

Run `stark` to browse [home data](storage.md#what-survives-a-reboot).
Press `2` for system health or `3` for generations. Use `↑` and `↓` to
select a generation and `Enter` to expand its changes.

`stark check` shows the checkout, failed units, boot overrides and
the generations in use.

| Label | Configuration |
| --- | --- |
| `booted` | Loaded at startup |
| `active` | Running now, including temporary changes from `stark test` |
| `profile` | Default for the next boot unless an EFI setting overrides it |

## Rebuild

Include new files with `git add -N PATH`. Keep secrets out of the flake:
anyone on the machine can read its copy in the Nix store.

| Goal | Command |
| --- | --- |
| Build without activating | `stark build` |
| Try the configuration until reboot | `stark test` |
| Apply on the next boot | `stark boot` |
| Apply now and on future boots | `stark switch` |

Use `stark boot` for kernel updates and mount changes. Both need a reboot.
For [changes to app persistence](storage.md#declare-application-state),
back up the affected data first.

## Apply a reviewed update

Test any pending boot changes first. Start with a clean checkout on `main`:

```sh
cd ~/Projects/stark && git pull --ff-only origin main
```

1. Run the [checks](../checks/README.md#running-tests). If they pass, run `stark boot`.
2. Check `sudo bootctl list` for overrides, [save temporary files](storage.md#before-rebooting)
   and reboot.
3. Verify the new generation with `stark check`. If startup fails,
   [boot a working generation](recovery.md#select-a-working-generation).

## Refresh pins locally

Commit or stash changes under `.tack/` first. List pins and groups with
`stark list pins`. For authenticated updates without the [secrets profile](secrets.md),
set `GH_TOKEN`.

| Update | Command |
| --- | --- |
| All pins | `stark update` or **Super+U** on the Stark desktop |
| One pin or group | `stark update nixpkgs` or `stark update core` |
| All except one pin or group | `stark update --exclude nixpkgs` |

`stark update` checks changes without activating them. Review `git diff`
before [rebuilding](#rebuild).

OpenCode plugin versions are pinned, but first use and uncached updates
require access to the npm registry.

## Firmware updates

For **Linux firmware and CPU microcode**, [update the Nixpkgs pin](#refresh-pins-locally),
then run `stark boot` and reboot.

For **UEFI and device firmware**, use [fwupd](https://github.com/fwupd/fwupd#basic-usage-flow-command-line)
on supported devices. **Rolling back NixOS cannot undo these updates.**
Connect AC power and have the LUKS passphrase ready in case
[TPM unlock](secure-boot.md#tpm-unlock) fails.

## Compare generations

`stark list` includes generations hidden from the boot menu.
Give 42 a test flight before retiring 41.

| Compare | Command |
| --- | --- |
| The system profile with its predecessor | `stark diff` |
| Generation 42 with its predecessor | `stark diff 42` |
| Two specific generations | `stark diff 40 42` |
| Booted and active source trees | `diff -ru /run/booted-system/src /run/current-system/src` |

## Prune generations

Wait for activation to finish. [Recover needed source files](recovery.md#recover-source-from-a-generation)
before pruning. Check `sudo bootctl list` and keep a
[working fallback](recovery.md#select-a-working-generation) in the menu.

`stark prune` keeps the latest five generations plus `active`, `booted`
and `profile`. To keep ten, run `stark prune 10`.

EFI overrides block pruning. If the boot menu update fails, fix the error
and verify the menu before rebooting. If pruning was interrupted,
[recover the saved links](recovery.md#recover-an-interrupted-prune) before retrying.

## Read previous logs

```sh
journalctl --list-boots
sudo journalctl -b -1 -k
sudo journalctl -b -1 -u UNIT
journalctl --user --list-boots
journalctl --user -b BOOT_ID
```

For user logs, use the boot ID if the current boot has no entries yet.
Journald keeps up to 14 days of archived logs, less under disk pressure.
