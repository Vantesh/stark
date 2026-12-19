# Maintenance

> *“How’d you solve the icing problem?”*<br>
> — Tony Stark, *Iron Man* (2008)

`stark` uses `$NH_OS_FLAKE`, so you can run it from any directory.

Each saved configuration is a generation. `stark status` shows the booted
generation (`booted`), the running configuration (`active`) and the default
for the next boot (`profile`). Check `sudo bootctl list` for overrides.

## Rebuild

Rebuilds preserve the [disk layout](storage.md#disk-encryption).
Include new files in the build with `git add -N PATH`.

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Command</th>
      <th align="left" width="600">Running now</th>
      <th align="left" width="600">Next boot</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>stark build</code></td>
      <td>Unchanged</td>
      <td>Unchanged</td>
    </tr>
    <tr>
      <td><code>stark test</code></td>
      <td>New config</td>
      <td>Unchanged</td>
    </tr>
    <tr>
      <td><code>stark boot</code></td>
      <td>Unchanged</td>
      <td>New config</td>
    </tr>
    <tr>
      <td><code>stark switch</code></td>
      <td>New config</td>
      <td>New config</td>
    </tr>
  </tbody>
</table>

Use `stark boot` for kernel updates. Even with `stark switch`, a new kernel
takes effect only after a reboot.

## Apply a reviewed update

Test any pending boot changes first. With a clean checkout on `main`, run

```sh
cd "$NH_OS_FLAKE" && git pull --ff-only origin main
```

After the [checks](#checks) pass, run `stark boot`. Check for boot overrides,
[save temporary files](storage.md#before-rebooting) and reboot.
Verify the result with `stark status`. If startup fails, see [Recovery](recovery.md).

## Refresh pins locally

Commit or stash any changes under `.tack/` first. `stark update` refreshes
the selected pins and runs checks without applying the changes.

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Command</th>
      <th align="left" width="1200">Selection</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>stark update --list</code></td>
      <td>List available pins and groups</td>
    </tr>
    <tr>
      <td><code>stark update</code> or <code>Super+U</code></td>
      <td>All pins</td>
    </tr>
    <tr>
      <td><code>stark update NAME</code></td>
      <td>One pin or group</td>
    </tr>
    <tr>
      <td><code>stark update --exclude NAME</code></td>
      <td>All except the named pin or group</td>
    </tr>
  </tbody>
</table>

Review `git diff` before [rebuilding](#rebuild). Resolve failed checks first.

## Firmware updates

Linux firmware and CPU microcode come from Nixpkgs. Run `stark update nixpkgs`,
review the changes, then run `stark boot` and reboot.

For UEFI and device updates through `fwupd`, connect AC power and have the
LUKS disk passphrase ready. **Rolling back NixOS cannot undo a firmware update.**

1. Run `fwupdmgr refresh`, then review `fwupdmgr get-updates`.
2. Run `fwupdmgr update` and follow the reboot prompts.
3. Check versions with `fwupdmgr get-devices`. If [TPM unlock](secureboot.md#tpm-unlock)
   fails, use the passphrase.

## Prune generations

`stark gen` lists all generations, including those hidden from the boot menu.
`stark gen diff 42` compares generation 42 with its predecessor.
Give 42 a test flight before retiring 41.

`stark gen prune` keeps the latest five generations by default and always
protects `active`, `booted` and `profile`. To keep more, pass a count of at
least five, e.g. `stark gen prune 10`.

Before confirming, check that the boot menu will still have a
[working fallback](recovery.md#select-a-working-generation).

Check `sudo bootctl list` if EFI settings block pruning. If the boot menu
update fails, pruning restores the generation links. Fix the error and
verify the menu before rebooting.

### Recover an interrupted prune

[Recover the saved generation links](recovery.md#recover-an-interrupted-prune)
before running another prune.

## Checks

Run from the repository root. The [VM tests](../../checks/README.md) need KVM.

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Change</th>
      <th align="left" width="1200">Command</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>All changes</td>
      <td><code>nix flake check -L</code></td>
    </tr>
    <tr>
      <td>Storage</td>
      <td>Also run <code>nix build --no-link -f checks/storage/persistence-vm.nix</code></td>
    </tr>
    <tr>
      <td>Installer</td>
      <td>Also run <code>nix build --no-link -f checks/installer/vm.nix</code></td>
    </tr>
  </tbody>
</table>
