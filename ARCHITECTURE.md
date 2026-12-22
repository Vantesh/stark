# Architecture

Stark keeps three decisions separate: what a machine runs, how to build it
and which data it keeps. A workstation and a headless machine can share a
shell without sharing hardware settings, identity or disk layout.

## System composition

The [flake](flake.nix) uses flake-parts to assemble complete NixOS systems
and reusable modules from the same definitions. [Host discovery](flake/hosts.nix)
finds machines under `hosts/`. Everything below a host uses explicit imports:
adding a file to `modules/` alone changes no system.

```text
hosts/jarvis/default.nix
├── Hardware, displays, power and local overrides
├── Desktop
│   └── Shell
├── Storage
├── Personal identity
├── Secrets
└── Agents
```

Every Stark host also gets the [system profile](profiles/system.nix). It
provides boot settings, shared services and the [login account](modules/home.nix).
The host selects the other [profiles](profiles/) independently, except that
the desktop already includes the shell.

### Who owns a setting?

The host owns facts about one machine, such as which displays it uses.
A profile groups features that belong together. A module owns the settings
that make one feature work, even when they span NixOS and Home Manager.

For example, a file transfer tool may need a firewall rule, a desktop
shortcut and somewhere to keep its settings. Keeping those declarations
together lets the feature disappear without leaving an open port or a
shortcut to a missing executable. Disabling the feature removes its
declarations, not the user's saved files.

### Reusable modules

The [public exports](flake/exports.nix) stop short of choosing a machine
configuration. A Home Manager export provides user settings for one app.
The NixOS shell and desktop exports use an existing account and leave
boot, storage and personal identity to the importing system. Integrations
that assume a Stark checkout are off by default.

## From source to a running system

```text
Host + profiles + pinned dependencies
                │
            Evaluation
                │
          Build or fetch
                │
        System in /nix/store
           ├── Activation → running services and user environment
           └── Boot entry → system loaded at startup
```

**Evaluation** combines the host's modules with [dependencies pinned by
Tack](.tack/pins.toml). NixOS defines the system and its services. Home
Manager contributes the user environment to the same build. Updating a
pin changes the inputs to the next evaluation, not the running machine.

**Builds** produce an immutable system in the Nix store. Each generation
links to the [exact source Nix evaluated](docs/recovery.md#recover-source-from-a-generation).
That includes tracked edits that might never have reached a Git commit.

**Activation** applies the configuration. The [Stark CLI](modules/apps/stark/) delegates
rebuilds to `nh`; systemd manages running services. Activation and boot
selection are separate. A temporary test can change the active system
without changing the boot default, while a boot-only rebuild does the reverse.

| State | Where to find it |
| --- | --- |
| System loaded at startup | `/run/booted-system` |
| Active system | `/run/current-system` |
| System profile, normally the next boot default | `/nix/var/nix/profiles/system` |

## Installation and boot

On a standard install, the [installer](installer/) uses Disko to create the
[disk layout](modules/system/storage/disk.nix). It [seeds](installer/seed.py)
the accounts and machine identity under `/persist`. Rebuilds reuse the layout.

The [storage profile](profiles/storage.nix) gives each boot a fresh root
filesystem. [Early boot](modules/system/storage/persistence.nix) verifies
the encrypted mounts and required files before restoring identity. A missing
mount stops startup rather than letting the machine create a second set of
accounts or keys on a temporary filesystem.

## Where data lives

A pathname tells an application where to write, but not how long the file
will live. The home directory stays on disk. Temporary mounts cover the
standard configuration, data and state directories inside it.

| Example | Backing storage | Lifetime |
| --- | --- | --- |
| Generated settings | Nix store | Follow the active configuration |
| `~/Projects` | `/home` | Survives reboots and rollbacks |
| A declared application database | `/persist/home/<user>` | Survives independently of the app |
| An undeclared log under `~/.local/state` | Temporary filesystem | Gone on reboot |
| `~/.cache` | `/var/cache` | Survives reboot, outside snapshots |

Modules [declare the paths they need](modules/system/homeState.nix).
The [storage profile](modules/system/storage/home.nix) turns those paths
into mounts through Preservation. Applications write directly to the
persisted files; nothing needs to copy them at shutdown. Without this
profile, the same modules use the host's ordinary home directory.

## Generations and snapshots

A generation records software and configuration. Booting an older one
changes which software opens a database, not which version of the database
it finds. A database migration can therefore outlive a system rollback.

[Local snapshots](docs/storage.md#local-snapshots) capture `/home` and
`/persist` separately from generations. They can recover a deleted file,
but losing the drive also loses its snapshots.

## Repository map

| Area | Source |
| --- | --- |
| Machines, hardware and overrides | [hosts/](hosts/) |
| Encrypted secrets and public recipients | [secrets/](secrets/) |
| Feature selection | [profiles/](profiles/) |
| Applications and agent workspaces | [modules/apps/](modules/apps/) · [modules/agents/](modules/agents/) |
| Desktop session, audio and fonts | [modules/desktop/](modules/desktop/) |
| Boot, storage and shared services | [modules/system/](modules/system/) |
| Host generation and installation | [installer/](installer/) |
| `stark` commands and completions | [modules/apps/stark/](modules/apps/stark/) |
| Host discovery, exports and dependencies | [flake/](flake/) · [Tack pins](.tack/pins.toml) |
| Tests and development workflow | [Checks](checks/README.md) · [Contributing](CONTRIBUTING.md) |
