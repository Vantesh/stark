# Tests

## Running tests

Run `nix flake check -L` from the repository root. Run the relevant KVM
test separately for changes that affect installation or boot:

`Checks` tests the exact PR head against its base.
Fast-forward `main` to the signed commit that passed CI. If the base moves,
rebase, sign the rewritten commits and wait for fresh checks.

| Change | Command |
| --- | --- |
| Installation, reinstall or hibernation | `nix build --no-link -f checks/installer/vm.nix` |
| Persistence across reboot, rebuild or rollback | `nix build --no-link -f checks/storage/persistence-vm.nix` |

For a focused check in `nix develop`:

```sh
pytest -q checks/stark/test_update.py
pytest -q checks/installer/
nix build --no-link .#checks.x86_64-linux.installer-sizing
```

For a focused check in `nix develop`:

```sh
pytest -q checks/stark/test_update.py
pytest -q checks/installer/
nix build --no-link .#checks.x86_64-linux.installer-sizing
```

[CI](../.github/workflows/ci.yml) runs only link, Actionlint and Gitleaks
checks for changes limited to documentation, artwork and workflows.
When Jarvis’s fingerprint package changes, reproduce the extra build with:

```sh
nix build -L --no-link .#nixosConfigurations.jarvis.config.services.fprintd.package
```

## Adding a test

Follow the [testing guidelines](../.github/CONTRIBUTING.md#testing).
Put the test with the feature: drive selection in [installer/](installer/),
`stark inspect` in [stark/](stark/), public modules in [exports.nix](exports.nix).

- **Python:** use `test_<subject>.py` and `test_<subject>_<behavior>`.
  Share fixtures in the feature’s `conftest.py`.
- **Nix:** register `<behavior>.nix` in [default.nix](default.nix).
  Register optional integrations by profile membership. Once registered,
  the test must fail if the integration stops working.
- **VM:** use `vm.nix` or `<scenario>-vm.nix` for tests that need a running
  system. Keep guest configuration beside the test and list the command above.
