# Maintenance

> *“How’d you solve the icing problem?”*<br>
> — Tony Stark, *Iron Man* (2008)

## Inspect the system

Run `stark` in a terminal to browse [home data](storage.md#what-survives-a-reboot).
Press `2` for system health or `3` for generations. Use `↑` and `↓` to see
what changed from the previous available generation. Use `PgUp` and `PgDn`
to scroll, `Enter` to expand the generation and `Esc` to go back.
Press `q` to quit.

`stark check` shows the checkout, failed units, boot overrides and
the generations in use.

| Label | Configuration |
| --- | --- |
| `booted` | Loaded at startup |
| `active` | Running now, including temporary changes from `stark test` |
| `profile` | Default for the next boot unless an EFI setting overrides it |

For boot overrides, check `sudo bootctl list`.

Keep a regular Git clone at `~/Projects/stark`. The installed CLI always uses
the XDG Projects path (`/persist/home/<user>/Projects/stark` with storage).
The shell sets `NH_OS_FLAKE` for `nh` and the standalone CLI.
To run the CLI without installing it, use `nix run .#stark -- --help`.
The [storage commands](storage.md#before-rebooting) inspect the running
host.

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

1. Run the [checks](#checks). If they pass, run `stark boot`.
2. Check `sudo bootctl list` for overrides, [save temporary files](storage.md#before-rebooting)
   and reboot.
3. Verify the new generation with `stark check`. If startup fails,
   [boot a working generation](recovery.md#select-a-working-generation).

## Refresh pins locally

Commit or stash changes under `.tack/` first. List pins and groups with
`stark list pins`. With the [secrets profile](secrets.md), Tack reads the
GitHub token from Nix. Otherwise, set `GH_TOKEN` for authenticated updates.

| Update | Command |
| --- | --- |
| All pins | `stark update` or **Super+U** via Noctalia’s NixOS Updates plugin |
| One pin or group | `stark update nixpkgs` or `stark update core` |
| All except one pin or group | `stark update --exclude nixpkgs` |

Updates check changes without activating them. If the pins are unchanged
and the clean checkout is already deployed, Stark skips the checks. Review `git diff` before
[rebuilding](#rebuild).

OpenCode downloads its plugins from the npm registry. Stark pins their
versions, but first use and uncached updates need network access.

## Firmware updates

For **Linux firmware and CPU microcode**, [update the Nixpkgs pin](#refresh-pins-locally),
then run `stark boot` and reboot.

For **UEFI and device firmware**, use [fwupd](https://github.com/fwupd/fwupd#basic-usage-flow-command-line)
on supported devices. **Rolling back NixOS cannot undo these updates.**
Connect AC power and have the LUKS passphrase ready in case
[TPM unlock](secure-boot.md#tpm-unlock) fails.

1. Run `fwupdmgr refresh`, then review `fwupdmgr get-updates`.
2. Run `fwupdmgr update` and follow the reboot prompts.
3. Check the installed versions with `fwupdmgr get-devices`.

## Compare generations

To compare the booted and active configurations, run:

```sh
diff -ru /run/booted-system/src /run/current-system/src
```

`stark check` shows the sources for `booted`, `active` and `profile`.
[Recover files](recovery.md#recover-source-from-a-generation) before pruning.

Run `stark list` to see all generations, including those hidden from the
boot menu. Give 42 a test flight before retiring 41.

| Compare | Command |
| --- | --- |
| The system profile with its predecessor | `stark diff` |
| Generation 42 with its predecessor | `stark diff 42` |
| Two specific generations | `stark diff 40 42` |

## Prune generations

Wait for any activation to finish. Check `sudo bootctl list` and keep a
[working fallback](recovery.md#select-a-working-generation) in the menu.

`stark prune` keeps the latest five generations plus `active`, `booted`
and `profile`. To keep ten, run `stark prune 10`.

EFI overrides block pruning. If updating the boot menu fails, Stark restores
the generation links. Fix the error and verify the menu before rebooting.

If a prune stops halfway, [recover the saved generation links](recovery.md#recover-an-interrupted-prune)
before running another prune.

## Read previous logs

```sh
journalctl --disk-usage
journalctl --list-boots
sudo journalctl -b -1 -k
sudo journalctl -b -1 -u UNIT
journalctl --user --list-boots
journalctl --user -b BOOT_ID
```

For user logs, use the boot ID if the current boot has no entries yet.
Journald keeps up to 14 days of archived logs, less under disk pressure.

## Checks

Run `nix flake check -L` from the repository root. For storage or installer
changes, also run the corresponding [VM test](../checks/README.md) with KVM:

| Change | Command |
| --- | --- |
| Storage | `nix build --no-link -f checks/storage/persistence-vm.nix` |
| Installer | `nix build --no-link -f checks/installer/vm.nix` |
