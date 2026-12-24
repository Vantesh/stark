{
  flake.modules.homeManager.desktop =
    {
      config,
      pkgs,
      ...
    }:
    let
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif monospace;
    in
    {
      home = {
        packages = [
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
    };
}
