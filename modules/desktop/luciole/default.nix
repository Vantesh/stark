{
  identity,
  config,
  pkgs,
  pins,
  ...
}:
{
  # Upstream includes Glycin loaders and Bubblewrap for thumbnailers.
  # Luciole uses GVfs for trash and remote folders.
  services.gvfs.enable = true;
  xdg.portal = {
    extraPortals = [ pins.luciole.packages.${pkgs.stdenv.hostPlatform.system}.default ];
    config.umbriel."org.freedesktop.impl.portal.FileChooser" = [
      "luciole"
      "gtk"
    ];
  };

  nix.settings = {
    extra-substituters = [ "https://noctalia.cachix.org" ];
    extra-trusted-public-keys = [
      "noctalia.cachix.org-1:pCOR47nnMEo5thcxNDtzWpOxNFQsBRglJzxWPp3dkU4="
    ];
  };
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/luciole";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/gvfs-metadata";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      lib,
      ...
    }:
    {
      programs.noctalia.settings.theme.templates.builtin_ids = [ "luciole" ];
      desktop.bindings."Super+E" = "luciole";
      xdg.mimeApps.defaultApplications = lib.genAttrs [
        "application/vnd.rar"
        "application/x-7z-compressed"
        "application/x-compressed-tar"
        "application/x-tar"
        "application/x-xz-compressed-tar"
        "application/x-zstd-compressed-tar"
        "application/zip"
        "inode/directory"
      ] (_: "dev.noctalia.luciole.desktop");
      xdg.configFile."luciole/config.toml".source = ./config.toml;
    };
}
