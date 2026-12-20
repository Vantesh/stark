{
  flake.modules.homeManager.desktop =
    {
      config,
      lib,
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
          iconTheme = "Colloid-Dark";
          style = "Darkly";
          font = {
            weight = 400;
          }
          // lib.optionalAttrs (sansSerif != [ ]) { family = builtins.head sansSerif; };
          fontFixed = {
            size = 12;
            weight = 400;
          }
          // lib.optionalAttrs (monospace != [ ]) { family = builtins.head monospace; };
        };
        misc.singleClickActivate = false;
      };
    };
}
