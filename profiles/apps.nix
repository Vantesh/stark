home: apps:
{ config, lib, ... }:
{
  options.apps = lib.mapAttrs (name: _: lib.mkEnableOption name // { default = true; }) apps;
  # Keep shared window rules ahead of optional app rules in the merged list.
  config.home-manager.users.${config.stark.user}.imports =
    builtins.attrValues (lib.filterAttrs (name: _: config.apps.${name}) apps)
    ++ [ home ];
}
