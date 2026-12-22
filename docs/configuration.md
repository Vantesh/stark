# Configuration

> *“If this is gonna be my workstation, I want it well-lit.”*<br>
> — Tony Stark, *Iron Man* (2008)

Change one machine in `hosts/<hostname>/default.nix`. Change a
[profile](../profiles/) when all machines using it should share the setting.
For a new machine, start with [installation](installation.md#choose-a-host).

## Hosts

The installer generates `hardware.nix` for the detected hardware and
`default.nix` for a desktop. For example, a headless host named `friday`
could use this `hosts/friday/default.nix`:

```nix
{ profiles, ... }:
{
  imports = [
    ./hardware.nix
    profiles.storage
    profiles.shell
  ];

  stark.user = "alice";
  time.timeZone = "Africa/Nairobi";
  system.stateVersion = "26.11";
}
```

Keep your generated `system.stateVersion` rather than copying the example
or changing it on upgrades. To split out machine-specific settings, import another
file alongside `./hardware.nix`, as [Jarvis](../hosts/jarvis/default.nix)
does for displays and power.

### Hostnames and partition labels

The directory name sets the hostname. **Don’t rename an installed host
that uses `profiles.storage`.** Stark derives [partition labels](../modules/system/storage/disk.nix)
from the hostname. A rebuild would look for labels that don’t exist.

### Installation identity

Set `stark.user` to the host’s only human login. Stark creates the account, adds it to
`wheel` and locks the root password. Use your own password for `sudo`.
Leave account management at its NixOS defaults. Each username must match
its key under `users.users`.

With `profiles.storage`, keep `stark.user` and its UID fixed. Boot checks
the saved account against the owner of the [home and cache](storage.md#disk-layout).
All generations share the account database on `/persist`. Password changes
made with `passwd` survive reboots and rebuilds.

## Profiles

Every host includes the [system profile](../profiles/system.nix). Select
the others in `imports`:

| Profile | Use it for |
| --- | --- |
| [`profiles.shell`](../profiles/shell.nix) | A command-line environment without a desktop |
| [`profiles.desktop`](../profiles/desktop.nix) | A graphical session, including the shell |
| [`profiles.agents`](../profiles/agents.nix) | OpenCode and its skills |
| [`profiles.personal`](../profiles/personal.nix) | A shared login and signing identity |
| [`profiles.secrets`](../modules/system/secrets.nix) | [Encrypted secrets](secrets.md) for the configured user |
| [`profiles.storage`](../profiles/storage.nix) | The [encrypted layout and persistence policy](storage.md) used by the installer |

For a new host with a custom disk layout, omit `profiles.storage`, define
your mounts and use the [NixOS installation tools](https://nixos.org/manual/nixos/stable/#sec-installation-manual).
Use `nixos-install --no-root-password` and set your login password before
rebooting. For example, with the system mounted at `/mnt` and `stark.user`
set to `alice`, run `sudo nixos-enter --root /mnt -c 'passwd alice'`.
The Stark installer requires `profiles.storage`.

### Disable an app

Optional apps are on by default. Find the name in the `apps` set
in the shell, desktop or agents profile. Set `apps.NAME = false;` in the
host's `default.nix`, replacing `NAME` with that name. Remove the override
to enable it again.

[Save temporary data](storage.md#before-rebooting) before you
[apply the change](#apply-changes). After rebooting, `stark inspect stale`
lists saved data left behind under `/persist`.

## Git identity

> *“I am Iron Man.”*<br>
> — Tony Stark, *Iron Man* (2008)

For one machine, set your [name and email](installation.md#save-a-new-host)
with `git config --global`. Home Manager owns the shared defaults in
`$XDG_CONFIG_HOME/git/stark`. Your writable `git/config` in the same XDG
config folder includes them with `include.path = stark`. Stark creates
that file only if it’s missing.

### Share an identity across hosts

Replace my login, Git identity, GitHub username and **public**
SSH signing key in [profiles/personal.nix](../profiles/personal.nix) before
importing `profiles.personal`. This enables commit signing and SSH for your
GitHub repositories. A host’s `stark.user` takes precedence over the profile default.

Before signing, run `ssh-add -l` locally and check that the agent offers
the configured key. A remote session may use a forwarded agent instead.

## Apply changes

Run `git add -N PATH` for new files. Try a change with `stark test`, then
use `stark switch` to keep it. For mount changes, [back up the affected
data](storage.md#declare-application-state), run `stark boot` and reboot.
See [Rebuild](maintenance.md#rebuild) for the other modes.

## Jarvis

Jarvis enables [hibernation](storage.md#swap-and-hibernation) and sets
`tpm2-device=auto` for `cryptroot`. [Enroll the TPM](secure-boot.md#tpm-unlock)
to unlock the drive automatically.

Update `goodix`, `libfprint` and `fprintd` together in
[pins.toml](../.tack/pins.toml) so the [fingerprint driver patches](../hosts/jarvis/fingerprint.nix)
still apply.
