{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/qBittorrent";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/qBittorrent";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    { pkgs, ... }:
    {
      home.packages = [ pkgs.qbittorrent ];
      xdg.mimeApps.defaultApplications = {
        "application/x-bittorrent" = "org.qbittorrent.qBittorrent.desktop";
        "x-scheme-handler/magnet" = "org.qbittorrent.qBittorrent.desktop";
      };
    };
}
