# Contributing to Stark

> *“Sometimes you gotta run before you can walk.”*<br>
> — Tony Stark, *Iron Man* (2008)

## Setup

```sh
nix develop
git config core.hooksPath .githooks
```

Run `git add -N PATH` so the flake sees new files. Format with `nix fmt`
or `nix fmt PATH`.

## Layout

- `hosts/` holds machine settings. The installer and `hosts/default.nix`
  share the [naming rules](../docs/installation.md#names) in `installer/host.json`.
- `modules/` holds shared configuration. Check [the layout](../docs/architecture.md)
  and pinned defaults before adding an override.
- `modules/cli/stark/` holds the CLI and Fish completions. Update both and
  the relevant guide when a command changes.
- Group pins in `.tack/pins.toml`. For fingerprint changes, run
  `stark update fingerprint` and [build the driver](../checks/README.md#fingerprint).
- Pin wallpapers in `assets/default.nix`. Publish a new tag for changed
  [release assets](https://github.com/vantesh/stark/releases/tag/assets-v1).
- Only encrypted data and public recipients belong in `secrets/`.
- Keep agent plans in each worktree’s `.tmp/tasks/`.

## Apps

Use `NAME.nix` or `NAME/default.nix` alongside native config files in
`modules/cli/` or `modules/desktop/`. Import the app in that directory’s
`default.nix`.

- For user settings alone, import a Home Manager module under `home-manager.users`.
- For persistent state or system settings, use a NixOS module. Keep Home Manager
  settings, Preservation rules, ports and shortcuts together. See
  [gh](../modules/cli/gh.nix) and [LocalSend](../modules/desktop/localsend.nix).
- Reuse the shared XDG paths. Keep caches separate from durable data.
- The CLI must work without a desktop. Enable integrations only when both apps are present.

Before removing an app, back up its data, [disable it](../docs/configuration.md#apps)
and boot the new generation. Check shortcuts, permissions and `stark inspect stale`.

## Style

- **Nix:** `lowerCamelCase` for locals, `kebab-case` for filenames.
- **Python:** `snake_case` for files and functions, `PascalCase` for classes,
  `UPPER_CASE` for constants. Annotate inputs. Use strict checks in production
  and the default preset in tests. Fix type errors instead of hiding them with casts or `Any`.
- **Docs:** Give commands in order. Put warnings before risky steps.

## Tests

Run `nix flake check -L` and the relevant [VM tests](../checks/README.md).
Reproduce bugs with a failing test where practical. Cover valid and rejected
inputs, especially around privileges, boot and data loss. Test headless and
desktop hosts, host overrides and optional app removal.

## Commits

Use `type(scope): summary` for [commits](../.githooks/commit-msg) and
[PR titles](workflows/pr-title.yml). Example: `fix(boot): keep the last working generation`.

- **Type:** `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`,
  `revert`, `style` or `test`.
- **Scope:** lowercase letters and digits, with single hyphens between words.
- **Summary:** start with a lowercase imperative verb. Skip the final period.
  Aim for 50 characters, up to 72 including the prefix. Leave a blank line before the body.

## Pull requests

Keep one change per PR. Use the [template](PULL_REQUEST_TEMPLATE.md) to explain
why and list checks run or skipped. [Report vulnerabilities privately](SECURITY.md).

Create area labels from `labeler.yml` in new repositories. Label tests by
area, shared test infrastructure and dev tools `tooling`, and docs-only PRs `docs`.

Fast-forward `main` only to the signed commit that passed CI. If the base
moves, rebase, sign the rewritten commits and rerun checks.
