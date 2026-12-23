<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/stark-dark-animated.svg">
    <img src=".github/assets/stark-light-animated.svg" width="240" alt="Stark">
  </picture>
</p>

<p align="center">
  <em>Proof that declarative systems have a heart.</em>
</p>

Stark is a NixOS configuration for x86-64 desktops and headless machines.
[Jarvis](hosts/jarvis/default.nix) is the configuration for a Dell Precision 5530.

## Getting started

- **Keep your current system:** [Import an app, shell or desktop](docs/reuse.md)
  without replacing your accounts or disk layout.
- **Install Stark:** [Boot from a NixOS USB](docs/installation.md) on a UEFI
  machine. The installer **erases the selected drive**.

On a fresh install, **home resets on reboot**. Personal folders such as
`~/Projects`, declared app data and `~/.cache` survive. Run `stark` before
rebooting to [check what you need to save](docs/storage.md#before-rebooting).

## Documentation

| Guide | Topics |
| --- | --- |
| [Architecture](docs/architecture.md) | Where to make changes in the repository |
| [Configuration](docs/configuration.md) | Hosts, profiles, applications and identity |
| [Storage and persistence](docs/storage.md) | What survives a reboot and how to keep app data |
| [Secrets](docs/secrets.md) | Host secrets and age key restoration |
| [Secure Boot](docs/secure-boot.md) | Signing keys and TPM2 unlock |
| [Maintenance](docs/maintenance.md) | Rebuilds, updates, generations and logs |
| [Recovery](docs/recovery.md) | Booting a working generation and restoring files |

## Contributing

See [Contributing](.github/CONTRIBUTING.md) for development conventions and
[Tests](checks/README.md) for the checks to run. Report security issues
[privately](.github/SECURITY.md).

## Did AI help with Stark?

> “Actually, he’s the boss. I just pay for everything and design everything
> and make everyone look cooler.”
>
> — Tony Stark, *Avengers: Age of Ultron*

<p align="center">
  <sub>Built in a cave, with a box of flakes.</sub>
</p>
