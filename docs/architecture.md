# Architecture

## Hosts

`flake.nix` loads the pins in `.tack/` and exposes systems, packages, the
installer and dev tools. `hosts/default.nix` turns `hosts/friday/` into
`nixosConfigurations.friday` if the name passes `installer/host.json` and
`default.nix` and `hardware.nix` are regular files. If present, `persist.json`
must also be a regular file.

Each `lib.nixosSystem` gets the host config, shared `identity.nix`, pins and
optional `hosts/NAME/persist.json`. Hosts [import modules directly](configuration.md#modules).

## Modules

| Directory | Contents |
| --- | --- |
| `modules/system/` | Account, sudo, Home Manager, XDG paths and activation backups |
| `modules/system/storage/` | Disko layout, Preservation rules, snapshots and `persist.json` |
| `modules/cli/` | Shell and terminal apps, including the `stark` CLI and its completions |
| `modules/desktop/` | Umbriel, Noctalia and graphical apps |

Each directory’s `default.nix` selects the imports. Apps declare their own
settings and persistent paths. WARP, secrets and the avatar are opt-in.

## Boot

`installer/` runs from the live ISO. It checks the target and calls Disko
to partition it. Rebuilds reuse the volumes. The first generation skips
secret decryption and boot signing so you can [restore keys](security.md).

1. The initrd unlocks LUKS and activates the swap and Btrfs volumes.
2. Stark mounts a temporary root, checks persistent mounts and restores account IDs before creating users.
3. Preservation mounts declared files and directories. `stark inspect home`
   reports the resulting user mounts. Parent directories created just to reach them are temporary.

## Generations

`stark boot` updates the system profile and boot menu. `stark switch` also
activates the generation immediately. EFI overrides can change which entry
boots. Compare `/run/booted-system/src` with `/run/current-system/src` to see
what changed since boot. `stark-source` identifies the Git revision for a
clean checkout or the source snapshot for a dirty checkout or installation.

Rollback leaves persistent data alone. An older service may fail to read
a database upgraded by a newer release.
