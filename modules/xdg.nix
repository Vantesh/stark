{
  flake.modules.homeManager.desktop = {
    xdg.mimeApps.enable = true;
    xdg.userDirs = {
      enable = true;
      createDirectories = true;
    };
  };

  flake.modules.homeManager.shell =
    {
      lib,
      osConfig,
      ...
    }:
    {
      xdg = {
        enable = true;
        localBinInPath = true;
      };
      home.preferXdgDirectories = true;
      programs.man.package = lib.mkIf osConfig.documentation.man.man-db.enable (lib.mkDefault null);
    };
}
