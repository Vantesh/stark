# Contributing to Stark

> *“Sometimes you gotta run before you can walk.”*<br>
> — Tony Stark, *Iron Man* (2008)

## Design principles

- Prefer application, NixOS and Home Manager defaults. Declare only what
  Stark changes. Explain why a non-obvious override is necessary.
- Make dependencies explicit. Hosts select profiles and own hardware
  settings and local overrides. Profiles list what they include. A shell-only
  host must work without a desktop or a personal profile.
- Keep firewall rules, persistent paths and shortcuts with the feature
  that needs them.
- Enable optional integrations only when both features are present.
  Removing one app should leave the other usable.
- Start with a direct implementation. Add a helper, wrapper or option
  only when you can point to repeated logic or a choice a real caller needs.

See [Architecture](ARCHITECTURE.md) for how the system fits together and
the [repository map](ARCHITECTURE.md#repository-map) for where to make changes.

## Development

| Goal | Run at the repository root |
| --- | --- |
| Enter the development shell | `nix develop` |
| Enable [Git hooks](.githooks/) for this checkout | `git config core.hooksPath .githooks` |
| Include a new file in local flake builds without staging its contents | `git add -N PATH` |

## Naming conventions

Name files and directories after what they do. When moving files, update
imports, test fixtures, guides and active task references in the same change.

- **Hosts** use lowercase names such as `jarvis` or `dum-e`. The directory
  under [`hosts/`](hosts/) sets the [hostname](docs/configuration.md#hostnames-and-partition-labels).
- **Nix** uses `lowerCamelCase` for local names and multiword module files,
  e.g. `hostLabel` and `homeState.nix`. Import modules in the relevant
  [profile](profiles/). Helpers need no special filename.
- **Python** uses `snake_case` for files and functions, `PascalCase` for
  classes and `UPPER_CASE` for constants.

## Add or remove an app

Add standalone packages to [`packages.nix`](modules/apps/packages.nix).
For configured apps, import one [app module](modules/apps/) in the profile.
Split out `home.nix` only when the settings work in plain Home Manager.

For a [per-host switch](profiles/apps.nix), define `flake.modules.homeManager.NAME`
and add `NAME = ../modules/apps/NAME.nix;` to the profile’s `apps` set.
That entry imports the module and enables it by default.

Before removing an optional module, [disable it](docs/configuration.md#disable-an-app)
on each affected host and rebuild so cleanup runs. Remove its file, profile
entries and host overrides together. Update the [app checks](checks/apps/).

## Code style

Run `nix fmt` for Nix and Python, including `install`. Pass paths to limit
formatting to the files you’re editing.

Use Pyrefly’s strict preset for production Python and the default preset
for tests. Annotate the data a caller needs to supply. Don’t add wrappers,
casts or `Any` just to silence the checker.

If you change a `stark` command, update its [shell completions](cli/)
and the relevant [guide](README.md#documentation).

## Documentation

Start with the reader’s goal. Let a heading or a short example do the work.
Explain why a choice matters, put warnings before the step they affect and
link to upstream manuals for tool details. Keep the Stark jokes.

The [README](README.md) explains why Stark exists and who it’s for.
[Architecture](ARCHITECTURE.md) explains how the system fits together and
why it works that way. Put procedures in the relevant [guide](docs/).
Keep the common path on one page and link to exceptional cases.

Use concrete examples that don’t depend on today’s app selection. Link to
[profiles](profiles/) or [exports](flake/exports.nix) for current choices.

## Testing

**What bug would this test catch?** A desktop can evaluate even when its
terminal shortcut points to a missing launcher. Check what it actually launches.

**What valid change would break this test?** Replacing an editor shouldn’t
break a storage check. Use a fixture for the storage rule and test an app’s
integration separately. Derive expected results from the requirement, not
from the code under test.

For bug fixes, [write a regression test](checks/README.md) first when
practical. Verify that it fails before the fix and passes after.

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

The [labeler](.github/labeler.yml) manages area labels. It skips adding
more than three labels at once. Use other labels for manual triage.
On a new repository, keep `documentation` and create `installer`, `storage`,
`desktop`, `apps`, `agents`, `cli`, `hosts`, `nix`, `ci` and `dependencies`.

Report vulnerabilities [privately](SECURITY.md).
