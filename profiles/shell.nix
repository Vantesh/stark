{ config, ... }:
let
  inherit (config.flake.modules) homeManager;
  apps = {
    atuin = ../modules/apps/atuin.nix;
    fastfetch = ../modules/apps/fastfetch;
    gh = ../modules/apps/gh.nix;
    helix = ../modules/apps/helix.nix;
    rbw = ../modules/apps/rbw;
    stark = ../modules/apps/stark;
    television = ../modules/apps/television;
  };
in
{
  imports = builtins.attrValues apps ++ [
    ../modules/apps/bash.nix
    ../modules/apps/bat.nix
    ../modules/apps/direnv.nix
    ../modules/apps/fish
    ../modules/apps/less.nix
    ../modules/apps/lez
    ../modules/apps/mise.nix
    ../modules/apps/nixIndex.nix
    ../modules/apps/packages.nix
    ../modules/apps/starship
    ../modules/apps/zoxide
    ../modules/xdg.nix
  ];

  flake.modules.nixos.shell = import ./apps.nix homeManager [ homeManager.shell ] (
    builtins.attrNames apps
  );
}
