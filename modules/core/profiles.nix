{ config, lib, ... }:
let
  inherit (config.flake.modules) homeManager;
  profile = name: apps: { config, ... }: {
    options.apps = lib.mapAttrs (app: _: lib.mkEnableOption app // { default = true; }) apps;
    config.home-manager.users.${config.stark.user}.imports = [
      homeManager.${name}
    ]
    ++ builtins.attrValues (lib.filterAttrs (app: _: config.apps.${app}) apps);
  };
in
{
  options.apps = lib.genAttrs [ "shell" "desktop" ] (
    _:
    lib.mkOption {
      type = lib.types.attrsOf lib.types.deferredModule;
      default = { };
    }
  );
  config.flake.modules.nixos = lib.mapAttrs profile config.apps;
}
