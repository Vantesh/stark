{
  flake.modules.homeManager.qbittorrent =
    { config, pkgs, ... }:
    let
      class = "^(org\\.qbittorrent\\.qBittorrent)$";
    in
    {
      persist.directories = [
        "${config.xdg.configHome}/qBittorrent"
        "${config.xdg.dataHome}/qBittorrent"
      ];
      home.packages = [ pkgs.qbittorrent ];
      xdg.mimeApps.defaultApplications = {
        "application/x-bittorrent" = "org.qbittorrent.qBittorrent.desktop";
        "x-scheme-handler/magnet" = "org.qbittorrent.qBittorrent.desktop";
      };
      wayland.windowManager.hyprland.settings.window_rule = [
        {
          name = "float-qbittorrent";
          match = { inherit class; };
          float = true;
        }
        {
          name = "qbittorrent-main";
          match = {
            inherit class;
            title = "^(qBittorrent.*)$";
          };
          size = [
            "monitor_w*0.7"
            "monitor_h*0.7"
          ];
        }
        {
          name = "qbittorrent-preview";
          match = {
            inherit class;
            title = "^(Preview selection)$";
          };
          size = [
            "monitor_w*0.4"
            "monitor_h*0.9"
          ];
        }
      ];
    };
}
