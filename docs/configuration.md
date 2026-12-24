# Configuration

> *“If this is gonna be my workstation, I want it well-lit.”*<br>
> — Tony Stark, *Iron Man* (2008)

## Hosts

The [installer](installation.md#choose-a-host) generates a desktop host.
For a headless machine, change the imports in `hosts/<hostname>/default.nix`:

```nix
imports = [
  ./hardware.nix
  profiles.storage
  profiles.shell
];
```

Keep `hardware.nix` and the original `system.stateVersion` across upgrades.

### Hostnames and partition labels

The host directory name sets the hostname. Use up to 63 lowercase letters,
digits and hyphens. Start with a letter and don’t end with a hyphen.
**Don’t rename an installed storage host.** The next build would look for
partition labels that don’t exist.

### Installation identity

Set `stark.user` to the only normal login. Keep mutable users, Shadow and
password-authenticated `sudo` enabled. Each username must match its key
under `users.users`. Set the login password in the installer, not in Nix.
The root password is locked.

With `profiles.storage`, **don’t change the login name or UID**: they must
match the [saved home and cache](recovery.md#inspect-and-back-up-files).
Change your password with `passwd`; it survives reboots, rebuilds and rollbacks.
If saving fails, the new password can work until reboot while the old one
remains on disk. Check that `/persist` is writable and run `passwd` again
with the new password before restarting.
Only the login password persists. Administrative changes such as `passwd -l`
and password expiry settings reset on reboot.

## Profiles

Every host includes the [system profile](../profiles/system.nix). Select
the others in `imports`:

| Profile | Use it for |
| --- | --- |
| [`profiles.shell`](../profiles/shell.nix) | A command-line environment without a desktop |
| [`profiles.desktop`](../profiles/desktop.nix) | A graphical session, including the shell |
| [`profiles.agents`](../profiles/agents.nix) | OpenCode and its skills |
| [`profiles.personal`](../profiles/personal.nix) | Login and signing identity, plus WARP, avatar and shortcuts on desktops |
| [`profiles.secrets`](../modules/system/secrets.nix) | [Encrypted secrets](secrets.md) for the configured user |
| [`profiles.storage`](../profiles/storage.nix) | The [encrypted layout and persistence policy](storage.md) used by the installer |

For a new host with a custom disk layout, omit `profiles.storage`, define
your mounts and use the [NixOS installation tools](https://nixos.org/manual/nixos/stable/#sec-installation-manual).
Use `nixos-install --no-root-password` and set your login password before
rebooting. For example, with the system mounted at `/mnt` and `stark.user`
set to `alice`, run `sudo nixos-enter --root /mnt -c 'passwd alice'`.
The Stark installer requires `profiles.storage`.

### Disable an app

Optional apps are on by default. Find the name in the profile’s `apps` set
and add `apps.NAME = false;` to the host’s `default.nix`. For example,
`apps.atuin = false;` disables shell history and agent thread capture by Atuin.
`apps.opencode = false;` disables OpenCode and its managed skills independently.
Task plans live in `.tmp/tasks` in each worktree.

[Save temporary data](storage.md#before-rebooting) before you
[rebuild](maintenance.md#rebuild). After rebooting, `stark inspect stale`
lists saved data left behind under `/persist`.

## Git identity

> *“I am Iron Man.”*<br>
> — Tony Stark, *Iron Man* (2008)

Use `git config --global` for your [name and email](installation.md#save-a-new-host)
and other personal settings. Leave the managed `~/.config/git/stark` alone.
New configurations include it automatically. If `~/.config/git/config`
already exists, include it there:

```ini
[include]
    path = stark
```

### Share an identity across hosts

Before importing `profiles.personal`, replace the login, Git identity,
GitHub username and **public** SSH key in [personal.nix](../profiles/personal.nix).
The profile enables commit signing and SSH for your GitHub repositories.
A host’s `stark.user` overrides the profile default. Check `ssh-add -l`
for the signing key.

On personal desktops, the Noctalia widget starts Cloudflare WARP on demand,
Super+F2 opens Hyprbinds, and the avatar follows the wallpaper palette.
Set `services.cloudflare-warp.enable` to `false` to disable WARP or to `true`
to enable it on a headless host.

## Jarvis

Run `stark update fingerprint` to update the [fingerprint pins](../.tack/pins.toml)
together. [Build the patched driver](../checks/README.md#running-tests) before deploying.
