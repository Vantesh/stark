{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/dconf";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.configHome}/gtk-3.0";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.configHome}/gtk-4.0";
      mode = "0700";
    }
  ];
  qt.enable = true;
  home-manager.users.${identity.login} =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif monospace;
      colors = ''
        @import url("noctalia.css");
      '';
    in
    {
      home = {
        pointerCursor = {
          enable = true;
          package = lib.mkDefault pkgs.colloid-cursors;
          name = lib.mkDefault "Colloid-dark-cursors";
          size = lib.mkDefault 24;
          dotIcons.enable = false;
          gtk.enable = true;
        };

        # Noctalia selects the light or dark variant and writes noctalia.css.
        packages = [
          pkgs.adw-gtk3
          pkgs.qtengine
          pkgs.darkly
        ];
        sessionVariables.QT_QPA_PLATFORMTHEME = "qtengine";
      };
      xdg.configFile."qtengine/config.json".text = builtins.toJSON {
        theme = {
          colorScheme = "${config.xdg.dataHome}/color-schemes/noctalia.colors";
          iconTheme = config.gtk.iconTheme.name;
          style = "Darkly";
          font = {
            family = builtins.head sansSerif;
            weight = 400;
          };
          fontFixed = {
            family = builtins.head monospace;
            size = 12;
            weight = 400;
          };
        };
        misc.singleClickActivate = false;
      };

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
