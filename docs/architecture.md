# Architecture

## Where to make a change

- For one machine, edit [its host directory](configuration.md#hosts). If it’s
  missing from the installer, check its [name and required files](../installer/host.json).
  Neither the directory nor the required files may be symlinks.
- For shared settings, edit a [profile](configuration.md#profiles). Shell changes
  also affect desktops.
- For one feature, edit its module. [Import new apps](../.github/CONTRIBUTING.md#add-or-remove-an-app)
  explicitly from the profile that uses them.
- Keep machine policy out of [public modules](reuse.md). Test them with an
  existing account and without Stark storage.

## Repository map

| Area | Source |
| --- | --- |
| Machines and shared features | [hosts/](../hosts/) · [profiles/](../profiles/) |
| Encrypted secrets and public recipients | [secrets/](../secrets/) |
| Applications and OpenCode | [modules/apps/](../modules/apps/) · [modules/agents/](../modules/agents/) |
| Desktop session, audio and fonts | [modules/desktop/](../modules/desktop/) |
| Boot, storage and shared services | [modules/system/](../modules/system/) |
| Host generation and installation | [installer/](../installer/) |
| `stark` commands and completions | [modules/apps/stark/](../modules/apps/stark/) |
| Host discovery, exports and dependencies | [flake/](../flake/) · [Tack pins](../.tack/pins.toml) |
| Development | [Tests](../checks/README.md) · [Contributing](../.github/CONTRIBUTING.md) |
