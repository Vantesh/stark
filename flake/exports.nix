{
  config,
  lib,
  pins,
  ...
}:
let
  inherit (config.flake.modules) homeManager nixos;
in
{
  flake = {
    homeModules = {
      fish = ../modules/apps/fish/home.nix;
      git = ../modules/apps/git/home.nix;
      kitty = ../modules/apps/kitty/home.nix;
    };

    nixosModules.shell = { config, ... }: {
      key = "stark:public-shell";
      imports = [
        nixos.user
        nixos.shell
      ];
      apps = lib.optionalAttrs (homeManager ? stark) { stark = lib.mkDefault false; };
      home-manager.users.${config.stark.user} = {
        imports = [ homeManager.home ];
        home.stateVersion = lib.mkDefault config.system.stateVersion;
      };
    };

    nixosModules.desktop = {
      key = "stark:public-desktop";
      imports = [
        config.flake.nixosModules.shell
        pins.preservation.nixosModules.default
        nixos.desktop
      ];
    };
  };
}
