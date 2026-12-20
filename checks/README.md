# Tests

## Where tests belong

Put each test with the feature it covers. For example, a drive selection
bug belongs in [installer/test_drives.py](installer/test_drives.py). A bug
in `stark inspect root` belongs in [stark/test_storage.py](stark/test_storage.py).

| Directory | What it covers |
| --- | --- |
| [installer/](installer/) | Checkout, drive selection, erase confirmation, disk sizing, mounts, passwords and diagnostics. The VM reinstalls over an encrypted drive, boots twice and tests hibernation. |
| [storage/](storage/) | Ordinary homes and the persistence VM, which checks what survives a reboot, rebuild or rollback and what happens when required files are missing. |
| [stark/](stark/) | CLI packaging, completions, updates, storage inspection and generation management. |
| [agents/](agents/) | Generated instructions, launcher isolation and optional history integration. |
| [apps/](apps/) | Shell shortcuts, desktop launchers, themes, generated settings and disabled apps. |
| [exports.nix](exports.nix) | Public modules in standalone Home Manager and NixOS configurations |
| [home/](home/) | Home Manager backups and persistence declarations. |
| [system/](system/) | Nix maintenance timers. |

## Writing tests

Test behavior through public interfaces. Tests should survive refactoring.

- Focus each test on one behavior.
- Assert the expected result, not just that a value exists.
- Give each test a predictable outcome. Avoid conditional assertions.
- Cover failure cases, boundary values and invalid inputs.
- Keep expected values independent of the code being tested.
- Prefer real implementations. Mock external boundaries when necessary.
- Avoid assertions that cannot fail.

Use the simplest test that would catch a regression. If existing tests
already cover the behavior, don't add another.

## Adding a test

- **Python:** name files `test_<subject>.py` and functions
  `test_<subject>_<behavior>`, e.g. `test_update_preserves_dirty_pins`.
  Share fixtures in the feature's `conftest.py`.
- **Nix:** use `<behavior>.nix` for configuration checks and sandboxed
  scripts. Register the check in [default.nix](default.nix).
- **VM:** use `vm.nix` or `<scenario>-vm.nix` when the test needs a running
  system. Keep guest configuration beside it. Add the command to the
  [maintenance guide](../.github/docs/maintenance.md#checks).

## Running tests

From the repository root, run `nix flake check -L` for Python tests, Nix
checks and linting. Run the [KVM tests](../.github/docs/maintenance.md#checks)
separately for installer or storage changes.

To check a single file or feature from the development shell:

```sh
pytest -q checks/stark/test_update.py
pytest -q checks/installer/
nix build --no-link .#checks.x86_64-linux.installer-sizing
```
