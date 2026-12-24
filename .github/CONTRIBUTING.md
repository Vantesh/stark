# Contributing to Stark

> *“Sometimes you gotta run before you can walk.”*<br>
> — Tony Stark, *Iron Man* (2008)

## Development

From the repository root:

| Goal | Command |
| --- | --- |
| Enter the development shell | `nix develop` |
| Enable [Git hooks](../.githooks/) for this checkout | `git config core.hooksPath .githooks` |
| Include a new file in local flake builds without staging its contents | `git add -N PATH` |
| Format Nix and Python | `nix fmt` or `nix fmt PATH` |

## Design principles

- Check the pinned upstream behavior before overriding a default. Keep overrides
  needed for correctness or reproducibility; leave preferences to users.
- Target the documented layout. When a convention changes, update its
  consumers rather than supporting both layouts. Preserve safeguards for
  security, data integrity and boot safety.
- Track only what a consumer needs. Derive related values from one authoritative
  declaration, including XDG paths. Keep disposable caches separate from state and data.
- Make dependencies explicit. Keep the shell usable without a desktop or
  personal profile. Enable integrations only when both features are present.
- Add dependencies, helpers and options only for a concrete need. Remove
  superseded code, tests and documentation together.

## Naming conventions

Use the [repository map](../docs/architecture.md#repository-map) to place new files.
When moving one, update its imports, fixtures, guides and active task references.

- **Hosts:** lowercase names such as `jarvis` or `dum-e`. See
  [hostname constraints](../docs/configuration.md#hostnames-and-partition-labels).
- **Nix:** `lowerCamelCase` for local names and module files, e.g. `homeState.nix`.
- **Python:** `snake_case` for files and functions, `PascalCase` for classes
  and `UPPER_CASE` for constants.

## Add or remove an app

Add standalone packages to [packages.nix](../modules/apps/packages.nix).
In [modules/apps/](../modules/apps/), Stark registers top-level `.nix` files
and directories with a `default.nix`. Keep helpers inside a subdirectory.
Keep firewall rules, persistent paths and shortcuts with the feature that needs them.
Split out `home.nix` only for settings usable in plain Home Manager.

For a [per-host switch](../profiles/apps.nix), define `flake.modules.homeManager.NAME`
and list `"NAME"` in the relevant [profile](../profiles/).
This enables the app by default.

Before removing an optional module, [disable it](../docs/configuration.md#disable-an-app)
on affected hosts and rebuild so cleanup runs. Remove the module, profile
entries and host overrides together. Update the [app checks](../checks/apps/).

## Code style

Use the same terms in code, tests and scripts. Name intermediate values when
they make a condition easier to follow or avoid repeating a long expression.
Keep straightforward expressions inline and follow each language’s idioms.

Use comments for non-obvious constraints, security decisions and upstream
limitations. Annotate Python inputs. Production code must pass strict type
checks; tests use the default preset. Don’t add wrappers, casts or `Any`
just to silence the checker.

When changing a `stark` command, update its [completions](../modules/apps/stark/stark.fish)
and [guide](../README.md#documentation).

## Documentation

Write for a task or decision. Give prerequisites and supported limits; put
warnings before risky steps. Name tools, commands and paths when readers need
them. Link to existing guidance. Omit configuration narration and change history.

## Testing

[Extend the smallest relevant test](../checks/README.md). Reproduce the bug
first when practical. Test the observable requirement, not upstream guarantees
or internal steps.

Reuse fixtures. Keep cases that catch distinct failures, especially around
privileges and data loss. Pair rejections with a valid control.

## Commit messages

Use `type(scope): summary` for [commits](../.githooks/commit-msg) and
[PR titles](workflows/pr-title.yml), e.g. `fix(boot): keep the last working generation`.

- **Type:** `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`,
  `revert`, `style` or `test`.
- **Scope:** lowercase letters and digits, with single hyphens between words.
- **Summary:** start with a lowercase imperative verb and omit the final period.
  Aim for 50 characters including the prefix; use 72 as a practical limit.
  Put rationale in the body after a blank line.

## Pull requests

Keep each PR focused on one change. Use the [template](PULL_REQUEST_TEMPLATE.md)
to explain why and list checks run or skipped. Report vulnerabilities
[privately](SECURITY.md).

On a new repository, create the area labels listed in [labeler.yml](labeler.yml).
Label tests by the area they cover. Reserve `tooling` for shared test
infrastructure and development tools. Use `docs` for documentation-only PRs.
