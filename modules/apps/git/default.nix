{
  flake.modules.homeManager.home = { config, ... }: {
    imports = [ ./home.nix ];
    persist.directories = [ "${config.xdg.configHome}/git" ];
  };
}
