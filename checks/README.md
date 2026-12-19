# Tests

Put each test with the feature it covers. For example, a drive selection
bug belongs in [installer/test_drives.py](installer/test_drives.py). A bug
in `stark storage` belongs in [stark/test_storage.py](stark/test_storage.py).

| Directory | What it covers |
| --- | --- |
| [installer/](installer/) | Checkout, drive selection, erase confirmation, disk sizing, mounts, passwords and diagnostics. The VM reinstalls over an encrypted drive, boots twice and tests hibernation. |
| [storage/](storage/) | The persistence VM checks what survives a reboot, rebuild or rollback and what happens when required files are missing. |
| [stark/](stark/) | CLI commands for configuration, updates, storage and system generations, including pruning. |
| [agents/](agents/) | Local instructions, managed policy files and launcher isolation. |
| [apps/](apps/) | Cleanup when apps are disabled. |
| [home/](home/) | Home Manager backups during activation. |
| [system/](system/) | Nix maintenance timers. |

## Add a test

- **Python:** name files `test_<subject>.py` and functions
  `test_<subject>_<behavior>`. Share fixtures in the feature's `conftest.py`.
- **Nix:** use `<behavior>.nix` for configuration checks and sandboxed
  scripts. Register the check in [default.nix](default.nix).
- **VM:** use `vm.nix` or `<scenario>-vm.nix` when the test needs a running
  system. Keep guest configuration beside it. Add the command to the
  [maintenance guide](../.github/docs/maintenance.md#checks).

See [CONTRIBUTING.md](../CONTRIBUTING.md#testing) for testing guidelines.

## Run tests

From the repository root, run `nix flake check -L` for Python tests, Nix
checks and linting. Run the [KVM tests](../.github/docs/maintenance.md#checks)
separately for installer or storage changes.

To check one feature from the development shell:

```sh
pytest -q checks/installer/
nix build --no-link .#checks.x86_64-linux.installer-sizing
```
