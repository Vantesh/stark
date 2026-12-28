<p align="center">
  <img src="assets/stark.png" width="320" alt="Stark — Tux with a Nix reactor beside a terminal topped by the Noctalia owl">
</p>

<p align="center">
  <em>Proof that declarative systems have a heart.</em>
</p>

**Stark** is my NixOS configuration for x86-64 machines. I use Fish, Atuin and
Television on every host, with Umbriel and Noctalia on the desktop.

**The root filesystem resets on reboot.** Run `stark` to see which files
will survive, save app data or compare system generations. Stark keeps
persistent data on encrypted Btrfs and takes hourly snapshots.

## Install

You’ll need UEFI, a dedicated drive, a NixOS USB and internet access.
**The installer erases the selected drive.** Read the
[installation guide](docs/installation.md) first.

## Guides

- [Configuration](docs/configuration.md) · [Daily use](docs/daily-use.md)
- [Storage](docs/storage.md) · [Maintenance](docs/maintenance.md)
- [Security](docs/security.md) · [Recovery](docs/recovery.md)

## Development

[Architecture](docs/architecture.md) · [Contributing](.github/CONTRIBUTING.md) · [Tests](checks/README.md)

**Did AI help with Stark?**

> “Actually, he’s the boss. I just pay for everything and design everything
> and make everyone look cooler.”
>
> — Tony Stark, *Avengers: Age of Ultron*

---

<p align="center">
  <sub>Built in a cave, with a box of flakes.</sub>
</p>
