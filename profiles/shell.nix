{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
in
{
  imports = [
    ../modules/apps/atuin.nix
    ../modules/apps/bash.nix
    ../modules/apps/bat.nix
    ../modules/apps/direnv.nix
    ../modules/apps/fastfetch
    ../modules/apps/fish
    ../modules/apps/gh.nix
    ../modules/apps/helix.nix
    ../modules/apps/less.nix
    ../modules/apps/lez
    ../modules/apps/mise.nix
    ../modules/apps/nixIndex.nix
    ../modules/apps/packages.nix
    ../modules/apps/rbw
    ../modules/apps/stark
    ../modules/apps/starship
    ../modules/apps/television
    ../modules/apps/zoxide
    ../modules/xdg.nix
  ];

  flake.modules.nixos.shell = import ./apps.nix homeManager.shell {
    inherit (homeManager)
      atuin
      fastfetch
      gh
      helix
      rbw
      stark
      television
      ;
  };
}
