{
  flake.modules.homeManager.shell = { config, ... }: {
    persist.directories = [
      "${config.xdg.dataHome}/direnv/allow"
      "${config.xdg.dataHome}/direnv/deny"
    ];
    programs.direnv = {
      enable = true;
      enableGitIntegration = true;
      silent = true;
    };
    programs.git.ignores = [ ".envrc.local" ];
  };
}
