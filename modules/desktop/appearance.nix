{
  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      persist.directories = [
        "${config.xdg.configHome}/dconf"
        "${config.xdg.configHome}/gtk-3.0"
        "${config.xdg.configHome}/gtk-4.0"
      ];
      home.pointerCursor = {
        enable = true;
        package = lib.mkDefault pkgs.colloid-cursors;
        name = lib.mkDefault "Colloid-dark-cursors";
        size = lib.mkDefault 24;
        dotIcons.enable = false;
      };

      gtk = {
        enable = true;
        cursorTheme = lib.mkDefault {
          inherit (config.home.pointerCursor) name;
          inherit (config.home.pointerCursor.gtk) size;
        };
        theme = {
          name = "adw-gtk3";
          package = pkgs.adw-gtk3;
        };
        iconTheme = {
          name = "Colloid-Dark";
          package = pkgs.colloid-icon-theme;
        };
        colorScheme = "dark";
      };
    };
}
