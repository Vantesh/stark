{
  flake.modules.homeManager.desktop = { lib, ... }: {
    xdg.mimeApps.enable = true;
    xdg.userDirs = {
      enable = true;
      createDirectories = lib.mkDefault true;
    };
  };

  flake.modules.homeManager.shell =
    {
      config,
      lib,
      osConfig,
      ...
    }:
    {
      xdg = {
        enable = true;
        localBinInPath = true;
      };
      home = {
        preferXdgDirectories = true;
        sessionVariables = {
          GOPATH = "${config.xdg.dataHome}/go";
          GOMODCACHE = "${config.xdg.cacheHome}/go/mod";
          NPM_CONFIG_CACHE = "${config.xdg.cacheHome}/npm";
          NPM_CONFIG_USERCONFIG = "${config.xdg.configHome}/npm/npmrc";
        };
        sessionPath = [ "${config.home.sessionVariables.GOPATH}/bin" ];
      };
      persist.directories = [
        "${config.xdg.configHome}/go"
        "${config.xdg.configHome}/npm"
        config.home.sessionVariables.GOPATH
      ];
      programs.man.package = lib.mkIf osConfig.documentation.man.man-db.enable (lib.mkDefault null);
    };
}
