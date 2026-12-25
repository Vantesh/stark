{
  flake.modules.homeManager.qbittorrent =
    { config, pkgs, ... }:
    let
      inherit (import ../../profiles/desktop/hyprland/floating.nix) size;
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
          size = size "0.7" "0.7";
        }
        {
          name = "qbittorrent-preview";
          match = {
            inherit class;
            title = "^(Preview selection)$";
          };
          size = size "0.4" "0.9";
        }
      ];
    };
}
