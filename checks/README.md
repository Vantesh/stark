# Tests

Run `nix flake check -L` from the repository root.

## KVM

Run these separately for changes to installation, accounts or storage:

| Change | Command |
| --- | --- |
| Installation, reinstall or hibernation | `nix build --no-link -f checks/installer/vm.nix` |
| Account ownership and persistence across reboot, rebuild or rollback | `nix build --no-link -f checks/storage/persistence-vm.nix` |

## Individual checks

From `nix develop`:

```sh
pytest -q checks/stark/test_update.py
pytest -q checks/installer/
nix build --no-link -L .#checks.x86_64-linux.{formatting,nix-lint,python}
nix build --no-link .#checks.x86_64-linux.{installer-revision,installer-sizing}
nix build --no-link .#checks.x86_64-linux.links
```

## Fingerprint

[CI](../.github/workflows/ci.yml) builds the Jarvis fingerprint package
when its output path changes or the base package can’t be evaluated:

```sh
nix build -L --no-link .#nixosConfigurations.jarvis.config.services.fprintd.package
```

## New tests

Keep tests with their feature: drive selection in `installer/`,
`stark inspect` in `stark/`, and activation in `home/`.

- **Python:** use `test_<subject>.py` and `test_<subject>_<behavior>`.
  Share fixtures in the feature’s `conftest.py`.
- **Nix:** register `<behavior>.nix` in [default.nix](default.nix).
  Test behavior such as rejecting unsafe input or preserving user data.
  Changing a shortcut, package list or preference should not break a test.
- **VM:** use `vm.nix` or `<scenario>-vm.nix`. Keep guest configuration
  beside the test and list the command above.
