# Hosts

> *“If this is gonna be my workstation, I want it well-lit.”*<br>
> — Tony Stark, *Iron Man* (2008)

`./install --generate HOSTNAME` creates two files in `hosts/HOSTNAME/`.

- `hardware.nix` contains the detected hardware configuration.
- `default.nix` sets the login, [profiles](architecture.md#profiles) and
  initial NixOS release.

## Hostnames and partition labels

Use a unique lowercase hostname, e.g. `jarvis`, `friday` or `dum-e`.
The directory name determines both `networking.hostName` and the
[partition labels](../../modules/system/storage/disk.nix).

**Keep the hostname after installation.** Renaming the directory leaves
the disk labels unchanged and can prevent the system from booting.

## Saved hosts

The installer builds from local `main`. Check that the hardware, login
and profiles match the target machine. If the host already exists on
`main`, commit any changes there before installing.

## Custom host

To configure a headless host named `friday`, run this from the repository
root on the target machine.

```sh
mkdir hosts/friday &&
  nixos-generate-config --show-hardware-config --no-filesystems > hosts/friday/hardware.nix
```

Create `hosts/friday/default.nix` with your login and the initial NixOS
release (`YY.MM`). Keep `system.stateVersion` unchanged on upgrades.

```nix
{ profiles, ... }:
{
  imports = [ ./hardware.nix profiles.storage profiles.shell ];
  stark.user = "LOGIN";
  system.stateVersion = "YY.MM";
}
```

For SSH access, set `services.openssh.enable = true;` and add the client’s
public key to `users.users.LOGIN.openssh.authorizedKeys.keys`.
[SSH](../../modules/system/ssh.nix) disables root login and password authentication.

Run `git add hosts/friday`, then [install](install.md#pick-a-host) with
`./install --host friday`.

## Saving a new host

On [first boot](install.md#first-boot), commit the host files staged by
the installer. If you sign commits with Bitwarden, [set up rbw](identity.md#ssh-with-rbw) first.

## Jarvis

The host enables [hibernation](storage.md#swap-and-hibernation) and sets
`tpm2-device=auto` for `cryptroot`. See [TPM unlock](secureboot.md#tpm-unlock)
for enrollment.

To update the [fingerprint driver](../../hosts/jarvis/fingerprint.nix), change
the versions of `goodix`, `libfprint` and `fprintd` together in
[pins.toml](../../.tack/pins.toml) so the patches still match.
