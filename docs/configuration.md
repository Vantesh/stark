# Configuration

> *“If this is gonna be my workstation, I want it well-lit.”*<br>
> — Tony Stark, *Iron Man* (2008)

Edit `hosts/NAME/default.nix` for one machine. Keep `./hardware.nix`,
`stark.diskId` and the original `system.stateVersion`.

## Modules

A headless host needs these imports:

```nix
imports = [
  ./hardware.nix
  ../../modules/system
  ../../modules/cli
];
```

Add any of these to the same list:

| Import | Effect |
| --- | --- |
| `../../modules/desktop` | Umbriel, Noctalia and graphical apps |
| `../../modules/system/warp.nix` | WARP service and a widget if Noctalia is running |
| `../../modules/system/secrets.nix` | Encrypted credentials. [Set up the host key](security.md#host-key) and encrypt each secret first. |

WARP starts on demand. On headless hosts use `systemctl start cloudflare-warp`
or `systemctl stop cloudflare-warp`.

## Apps

Before disabling an app, close it, back up its data and check `stark inspect home`.

Edit `modules/cli/default.nix` or `modules/desktop/default.nix` for all hosts
that import them. For one host, add imports or use `disabledModules` at the
same level as the original import. This example adds OpenCode and drops
LocalSend (NixOS) and Btop (Home Manager):

```nix
{ identity, ... }: {
  imports = [
    ./hardware.nix
    ../../modules/system
    ../../modules/cli
    ../../modules/desktop
    ../../modules/cli/opencode
  ];
  disabledModules = [ ../../modules/desktop/localsend.nix ];
  home-manager.users.${identity.login}.disabledModules = [ ../../modules/cli/btop.nix ];
  # Keep the rest of your host settings here.
}
```

- LocalSend opens TCP and UDP port 53317.
- OpenCode plugins need registry access on first use and uncached updates.
- Btop works headless. Cava uses the desktop theme.
- Replacing Kitty? Set `xdg.terminal-exec.settings.default` in Home Manager
  to the new terminal’s desktop ID. Test the scratchpad and update window
  before removing Kitty. Both pass terminal-specific launch options.

## Host settings

Set `time.timeZone` and other options alongside `stark.diskId`. For a separate
file, import `./power.nix` and run `git add -N hosts/NAME/power.nix`.

For the Jarvis avatar, add `{ identity, ... }:` before the host’s attribute
set and put this inside it:

```nix
home-manager.users.${identity.login}.imports = [ ../../modules/desktop/noctalia/avatar.nix ];
```

## Git

> *“I am Iron Man.”*<br>
> — Tony Stark, *Iron Man* (2008)

All CLI hosts use `identity.nix`. Set `name` and `email` for commits.
`githubLogin` selects which GitHub account’s HTTPS URLs Git rewrites to SSH.
Set `sshPublicKey` to sign commits by default, or omit it for unsigned
commits. Keep the private key out of Git.

Use `git config --global` for local overrides. If you restored
`~/.config/git/config`, check that it includes Home Manager’s defaults:

```ini
[include]
    path = stark
```

```sh
ssh-add -l
git config --show-origin --get user.email
git config --show-origin --get commit.gpgsign
```

## Password

Root is locked. Run `passwd` for your login and `sudo` password. All
generations use `/persist/etc/login`. If saving fails, check that `/persist`
is writable and repeat `passwd` before rebooting.

## Renames

Finish pending restores and save temporary files first. **Keep the disk ID,
UID and subordinate IDs unchanged.**

- **Hostname:** `git mv` the host directory and `secrets/recipients/NAME.pub`
  if present. Use `sudo nixos-rebuild boot --flake .#NEW_NAME` for the first build.
- **Login:** Changing `identity.nix` affects every host. `/home/<login>` and
  its backing directory change too. Back up and migrate offline or reinstall
  before booting with the new login.

## Rebuild

Follow the [rebuild steps](maintenance.md#rebuild). After removing an app,
use `stark inspect stale` to find unclaimed data. Compare it with your
backup before deleting anything.
