# Use Stark in another flake

Import a [public module](../flake/exports.nix) to keep your existing
accounts, login shell and disk layout. Use recent Nixpkgs and Home Manager
on `x86_64-linux`.

Add `inputs.stark.url = "github:Vantesh/stark";` and pass `stark` to `outputs`.

## Import one app

Choose `stark.homeModules.fish`, `.git` or `.kitty`. For example:

```nix
modules = [
  ./home.nix
  stark.homeModules.git
];
```

For Git, [include Stark’s defaults](configuration.md#git-identity) if you
already have a configuration file.

## Import the shell or desktop

Both imports enable Atuin, including agent thread capture. Set
`apps.atuin = false;` to opt out. The Stark CLI and checkout integrations
are off by default.

For the [desktop](../profiles/desktop.nix), allow unfree packages and
disable any other greeter. Review the [optional apps](configuration.md#disable-an-app)
before activation: some open firewall ports on all networks.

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
