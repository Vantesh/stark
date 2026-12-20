{
  flake.modules.homeManager.gh = { config, pkgs, ... }: {
    home.packages = [ pkgs.gh ];
    persist.directories = [ "${config.xdg.configHome}/gh" ];
  };
}
