# Maintenance

> *“How’d you solve the icing problem?”*<br>
> — Tony Stark, *Iron Man* (2008)

## Rebuild

The installed `stark` uses the configured checkout from any directory.
Keep, updates and rebuilds take turns. Activation and pruning also exclude
each other. Wait for the running command to finish before retrying.
Direct `nh` and Nix commands bypass these locks.
For a standalone CLI, point `NH_OS_FLAKE` at a regular Git clone. Linked
worktrees aren’t supported.

Builds include local edits. Use `git add -N PATH` for new files.
**Keep secrets out of the flake.** Anyone on the machine can read the Nix store.

| Command | Effect |
| --- | --- |
| `stark build` | Build only |
| `stark test` | Activate until reboot |
| `stark boot` | Update the system profile and boot menu |
| `stark switch` | Activate now and update the profile and boot menu |

Use `stark boot` for the first rebuild, kernel updates and mount changes.
Back up app data before changing persistence.

1. Run `stark boot`. Check `sudo bootctl list` for overrides and a working fallback.
2. Save anything you need from `stark inspect home --filter clears`.
3. Run `sudo reboot`. Check `stark list` for the expected `booted` generation and `systemctl --failed` for errors.

## Checkout

Test pending generations first. Commit your host and start with a clean `main`.
For a fork, fetch from `upstream` instead of `origin`. Add it once with
`git remote add upstream https://github.com/Vantesh/stark.git`.

```sh
cd "$NH_OS_FLAKE"
git status
git remote -v
git fetch origin main
git log --oneline --left-right HEAD...FETCH_HEAD
git diff HEAD...FETCH_HEAD
```

If only `>` appears, run `git merge --ff-only FETCH_HEAD`. If both `<` and `>`
appear, the branches have diverged. Use `git merge FETCH_HEAD` and resolve
conflicts, or `git merge --abort` to cancel. Run `nix flake check -L` before rebuilding.

## Dependencies

Commit or stash changes in `.tack/` first. For authenticated updates without
`modules/system/secrets.nix`, supply `GH_TOKEN` through your secret manager.

| Command | Scope |
| --- | --- |
| `stark list pins` | Show pins and groups |
| `stark update` or `Super+U` | All pins |
| `stark update nixpkgs` | Nixpkgs only |
| `stark update core` | Core group |
| `stark update --exclude nixpkgs` | All except Nixpkgs |

Updates skip `nix flake check -L` only when the tracked checkout is clean
and its revision matches both the active system and the system profile.
Review `git diff HEAD -- .tack/` and run `stark build` before committing.
The flake checks evaluate each host but don’t build every kernel module.

## Firmware

For Linux firmware and CPU microcode, run `stark update nixpkgs`, then
`stark boot` and reboot.

**NixOS rollback can’t undo UEFI or device firmware updates.** Connect AC
power and keep the LUKS passphrase handy in case TPM unlock fails.
See [fwupd](https://github.com/fwupd/fwupd#basic-usage-flow-command-line) for supported devices.

## Generations

`stark list` includes generations hidden from the boot menu. `booted` is
the one loaded at startup, `active` is running now, and `profile` is the
next boot default unless EFI overrides it.

| Command | Comparison |
| --- | --- |
| `stark diff` | Profile vs. previous generation |
| `stark diff 42` | Generation 42 vs. its predecessor |
| `stark diff 40 42` | Generations 40 and 42 |
| `diff -ru /run/booted-system/src /run/current-system/src` | Booted vs. active source |

## Pruning

1. Wait for activation to finish. Test the new generation and check `sudo bootctl list` for a fallback. EFI overrides block pruning.
2. Copy any source you need from `/nix/var/nix/profiles/system-N-link/src`.
3. Preview with `stark prune --dry-run`. Run `stark prune` or press `P` in **History**.
   This keeps the latest five plus `active`, `booted` and `profile`. Use `stark prune 10` to keep ten.
4. Check the boot menu before rebooting. If interrupted, [recover saved links](recovery.md#interrupted-prune) before retrying.

Pruning removes generation links. Garbage collection frees unused store
paths on Sunday evenings or under disk pressure. Both leave Btrfs snapshots alone.

## Logs

```sh
journalctl --list-boots
sudo journalctl -b -1 -k
sudo journalctl -b -1 -u UNIT
journalctl --user --list-boots
journalctl --user -b BOOT_ID
```

Use a `BOOT_ID` from the user journal. Journald keeps up to 14 days of
archived logs, less under disk pressure.
