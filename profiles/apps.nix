homeManager: profile: names:
{ config, lib, ... }:
{
  options.apps = lib.genAttrs names (name: lib.mkEnableOption name // { default = true; });
  # Keep shared window rules ahead of optional app rules in the merged list.
  config.home-manager.users.${config.stark.user}.imports =
    map (name: homeManager.${name}) (lib.filter (name: config.apps.${name}) names)
    ++ [ homeManager.${profile} ];
}
