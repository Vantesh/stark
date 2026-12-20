# Use Stark in another flake

Import a [public module](../flake/exports.nix) to keep your existing
accounts, login shell and disk layout. Use recent Nixpkgs and Home Manager
on `x86_64-linux`.

| What you want | Import |
| --- | --- |
| One app’s user settings | `stark.homeModules.NAME` |
| The command-line environment | `stark.nixosModules.shell` |
| The graphical session and shell | `stark.nixosModules.desktop` |

Add `inputs.stark.url = "github:Vantesh/stark";` and pass `stark` to `outputs`.

## Import one app

In your flake’s Home Manager module list, replace `NAME` with a
[Home Manager export](../flake/exports.nix):

```nix
modules = [
  ./home.nix
  stark.homeModules.NAME
];
```

## Import the shell or desktop

For the desktop, allow unfree packages and disable any other greeter.
Review the [desktop profile](../profiles/desktop.nix) before activating
it. Optional apps can open firewall ports on all networks.

Include Home Manager once in your NixOS modules. Set `stark.user` to an
existing account and replace `shell` with `desktop` for a graphical session:

```nix
modules = [
  ./configuration.nix
  home-manager.nixosModules.home-manager
  stark.nixosModules.shell
  {
    stark.user = "alice";
    home-manager.useGlobalPkgs = true;
  }
];
```

Both [NixOS imports](../checks/exports.nix) leave the [Stark CLI](maintenance.md)
and checkout integrations off by default.
