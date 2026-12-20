{
  config,
  inputs,
  pins,
  lib,
  ...
}:
let
  inherit (config.flake.modules) homeManager;
in
{
  flake.modules = {
    nixos.user = {
      options.stark = {
        user = lib.mkOption { type = lib.types.nonEmptyStr; };
        personal = lib.mkOption {
          type = lib.types.bool;
          internal = true;
          default = false;
        };
      };
    };

    nixos.system = { config, pkgs, ... }: {
      imports = [ inputs.home-manager.nixosModules.home-manager ];
      users.users.${config.stark.user} = {
        isNormalUser = true;
        extraGroups = [ "wheel" ];
        shell = pkgs.fish;
      };
      home-manager = {
        useGlobalPkgs = true;
        useUserPackages = true;
        sharedModules = [
          homeManager.home
          { home.stateVersion = lib.mkDefault config.system.stateVersion; }
        ];
      };
    };
    homeManager.home = { osConfig, ... }: {
      _module.args = {
        inherit pins;
        inherit (osConfig.stark) personal;
        appEnabled = name: osConfig.apps.${name} or false;
      };
    };
  };
}
