# Contributing to Stark

> *“Sometimes you gotta run before you can walk.”*<br>
> — Tony Stark, *Iron Man* (2008)

## Design principles

- Keep hardware settings and local overrides in [`hosts/`](hosts/).
- Put shared behavior in [`modules/`](modules/). A shell-only host should
  work without a desktop or a personal profile.
- Keep application settings with the application. For example, the
  [LocalSend module](modules/apps/localsend.nix) installs the package and
  defines its window rule.

See [Modules and profiles](.github/docs/architecture.md) for the directory
layout and examples.

## Tech stack

<table>
  <thead>
    <tr>
      <th align="left" width="34%">Component</th>
      <th align="left" width="1200">Tools</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>System</td>
      <td>NixOS and Home Manager, composed with flake-parts</td>
    </tr>
    <tr>
      <td>Dependencies</td>
      <td>Tack pins the versions in <code>.tack/</code></td>
    </tr>
    <tr>
      <td>Desktop</td>
      <td>Hyprland and Noctalia</td>
    </tr>
    <tr>
      <td>Installation</td>
      <td>Python and Disko for installation and disk layout</td>
    </tr>
    <tr>
      <td>CLI</td>
      <td>Python with Fish completions</td>
    </tr>
    <tr>
      <td>Tests</td>
      <td>pytest and NixOS VM tests</td>
    </tr>
  </tbody>
</table>

## Development

Run `nix develop` from the repository root to enter the development shell.
To enable the [Git hooks](.githooks/) for this checkout, run

```sh
git config core.hooksPath .githooks
```

Nix ignores untracked files. Use `git add -N PATH` to include a new file
in local builds without staging its contents.

## Naming conventions

- **Hosts** use lowercase names such as `jarvis` or `dum-e`. The directory
  under [`hosts/`](hosts/) sets the [hostname](.github/docs/hosts.md#hostnames-and-partition-labels).
- **Nix** uses `lowerCamelCase` for local names and multiword module files,
  e.g. `hostLabel` and `missionCenter.nix`. Prefix helper files with `_`
  to exclude them from automatic module discovery.
- **Python** uses `snake_case` for files and functions, `PascalCase` for
  classes and `UPPER_CASE` for constants. Name test files `test_<subject>.py`
  and test functions `test_<subject>_<behavior>`, e.g. `test_update_preserves_dirty_pins`.

## Code style

Use `nixfmt` for Nix and `ruff format` for Python. Keep formatting changes
local to the code you’re editing.

If you change a `stark` command, update its [Fish completions](modules/apps/stark/stark.fish)
and the relevant [guide](README.md#documentation).

## Testing

Before adding a test, ask: **What real bug would this test catch?**

Test behavior, not implementation details.

- Assert the expected result, not just that a value exists.
- Give each test a predictable outcome. Avoid conditional assertions.
- Cover failure cases, boundary values and invalid inputs.
- Keep expected values independent of the code being tested.
- Avoid duplicate tests and assertions that cannot fail.

For a bug fix, add a regression test [for the affected feature](checks/README.md) when possible.
Verify that it fails before the fix and passes after.

You can run a single test file from the development shell, for example

```sh
pytest -q checks/stark/test_update.py
```

Run `nix flake check -L` for the full flake checks. Changes to the installer
or storage also have [separate VM tests](.github/docs/maintenance.md#checks)
that require KVM.

## Commit messages

Use `type(scope): summary` for commit subjects and pull request titles.

- **Type** identifies the kind of change. Use `feat` for a new feature,
  `fix` for a bug fix and `refactor` for a change that preserves behavior.
  Other accepted types are `build`, `chore`, `ci`, `docs`, `perf`, `revert`,
  `style` and `test`.
- **Scope** names the affected area, e.g. `boot`, `cli` or `secure-boot`.
  Use lowercase letters and digits, with single hyphens between words.

The [commit hook](.githooks/commit-msg) and [PR title check](.github/workflows/pr-title.yml)
enforce this format.

### Writing the summary

- Start with an imperative verb such as `add`, `fix` or `remove`.
- Use lowercase after the colon, except for proper nouns.
- Describe the actual change. Prefer `keep five boot entries` over `improve boot handling`.
- Omit filler and unnecessary qualifiers.
- Aim for 50 characters for the entire subject, including the prefix.
  Treat 72 as a practical upper limit.
- Omit the trailing period.
- Save the rationale for the commit body. Separate it from the subject
  with a blank line.

```text
fix(boot): keep the last working generation
feat(cli): show pending boot changes
docs(install): clarify disk space requirements
```

## Pull requests

Keep each pull request focused on one change. Use the [template](.github/PULL_REQUEST_TEMPLATE.md)
to explain what changed, why and how you tested it. Mention any checks
you couldn’t run.

Report vulnerabilities [privately](SECURITY.md).
