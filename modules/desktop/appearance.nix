{
  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      colors = ''
        @import url("noctalia.css");
      '';
    in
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
        gtk.enable = true;
      };

      # Noctalia selects the light or dark variant and writes noctalia.css.
      home.packages = [ pkgs.adw-gtk3 ];
      gtk = {
        enable = true;
        gtk3.extraCss = colors;
        gtk4.extraCss = colors;
        iconTheme = {
          name = "Colloid-Dark";
          package = pkgs.colloid-icon-theme;
        };
      };
    };
}
