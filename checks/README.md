# Tests

## Running tests

Run `nix flake check -L` for Python tests, Nix checks and linting.
For installer or storage changes, run the [KVM tests](../docs/maintenance.md#checks)
separately. They catch failures that only show up after boot.

`Checks` tests the PR head against its base and runs on pushes to `main`.
Fast-forward `main` to the signed commit that passed CI. If the base moves,
rebase, sign the rewritten commits and wait for fresh checks.

| Changes | Local equivalent |
| --- | --- |
| Guides, project Markdown or artwork | `nix build --no-link .#checks.x86_64-linux.links` |
| Workflows or actionlint configuration | `nix build --no-link .#checks.x86_64-linux.actionlint` |
| Both | Run both checks |
| Anything else, including pins or agent instructions | `nix flake check -L` includes both |

PR titles and labels run separately. The labeler reads the base repository’s
rules without checking out PR code. The weekly Tack job checks pins before
opening its update PR.

To check one file or feature in the development shell:

```sh
pytest -q checks/stark/test_update.py
pytest -q checks/installer/
nix build --no-link .#checks.x86_64-linux.installer-sizing
```

## Where tests belong

Follow the feature. A drive selection bug belongs in
[installer/test_drives.py](installer/test_drives.py), a `stark inspect root`
bug in [stark/test_storage.py](stark/test_storage.py).

| Directory | What it covers |
| --- | --- |
| [installer/](installer/) | Host generation, disk selection and installation. The VM tests reinstalling, booting and hibernating. |
| [storage/](storage/) | Ordinary homes and persistence across reboot, rebuild and rollback |
| [stark/](stark/) | CLI packaging, completions, updates, storage inspection and generation management |
| [agents/](agents/) | Shared instructions, launcher isolation and task tracking |
| [apps/](apps/) | Shell and desktop integrations with optional apps enabled and disabled |
| [exports.nix](exports.nix) | Public modules in standalone Home Manager and NixOS configurations |
| [home/](home/) | Home Manager backups and persistence declarations |
| [system/](system/) | Nix maintenance timers |

## Writing tests

Choose the smallest test that catches the regression. If an existing test
already catches it, use that one.

- Exercise one behavior through a public interface, including failure cases.
- Assert a specific result independent of the implementation. Avoid conditional assertions.
- Use real implementations where possible. Mock external dependencies when necessary.
- Register optional integrations by profile membership. Once registered,
  the test must fail if the integration stops working. Use a fixture for
  shared behavior instead of listing the apps installed today.

## Adding a test

- **Python:** name files `test_<subject>.py` and functions
  `test_<subject>_<behavior>`, e.g. `test_update_preserves_dirty_pins`.
  Share fixtures in the feature's `conftest.py`.
- **Nix:** use `<behavior>.nix` for configuration checks and sandboxed
  scripts. Register the check in [default.nix](default.nix).
- **VM:** use `vm.nix` or `<scenario>-vm.nix` when the test needs a running
  system. Keep guest configuration beside it. Add the command to the
  [maintenance guide](../docs/maintenance.md#checks).
