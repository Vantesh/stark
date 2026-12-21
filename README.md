<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/stark-dark-animated.svg">
    <img src=".github/assets/stark-light-animated.svg" width="240" alt="Stark">
  </picture>
</p>

<p align="center">
  <em>Proof that declarative systems have a heart.</em>
</p>

Stark is my NixOS configuration for desktops and headless machines. I use it
on [Jarvis](hosts/jarvis/default.nix), my Dell Precision 5530.

## Why Stark?

I want to be able to rebuild my workstation without remembering every
change I made to it. I also want to take my shell to another machine
without bringing along my desktop, hardware settings or Git identity.

Each machine chooses [profiles](profiles/) that share the same underlying
modules. The desktop includes the shell. A headless machine can use the
shell on its own.

Stark makes a deliberate choice about what to keep. On a standard install,
personal folders like `~/Projects` survive reboots automatically. Application
settings, data and state under `~/.config`, `~/.local/share` and `~/.local/state`
start fresh unless Stark generates them or explicitly keeps them.

That gives me two ways to undo a mistake. I can boot an older system
without rewinding my work, or restore a file from a local snapshot
without rolling back the system.

## Getting started

**Installing Stark erases the selected drive.** The [USB installer](docs/installation.md)
sets up an encrypted system on an x86-64 UEFI machine. After installation,
use `stark` to rebuild, update dependencies and compare generations.

Already have a NixOS or Home Manager configuration?
[Import individual modules or a profile](docs/reuse.md) and keep your
existing users and disk layout.

## Documentation

- [Architecture](ARCHITECTURE.md) — how Stark builds a system and where data lives
- [Configuration](docs/configuration.md) — hosts, profiles, applications and identity
- [Storage and persistence](docs/storage.md) — what survives a reboot and how to keep app data
- [Maintenance](docs/maintenance.md) — rebuilds, updates, generations and logs
- [Secure Boot](docs/secure-boot.md) — signing keys and TPM unlock
- [Secrets](docs/secrets.md) — how a host gets its secrets and where to restore its age key
- [Recovery](docs/recovery.md) — boot a working system or restore files

## Contributing

See [Contributing](CONTRIBUTING.md) for development conventions and
[Tests](checks/README.md) for the checks to run. Report security issues
[privately](SECURITY.md).

<p align="center">
  <sub>Built in a cave, with a box of flakes.</sub>
</p>
