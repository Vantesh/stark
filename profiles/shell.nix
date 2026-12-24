{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
  apps = [
    "atuin"
    "fastfetch"
    "gh"
    "helix"
    "rbw"
    "stark"
    "television"
  ];
in
{
  imports = [ ../modules/xdg.nix ];

  flake.modules.nixos.shell = import ./apps.nix homeManager [ homeManager.shell ] apps;
}
