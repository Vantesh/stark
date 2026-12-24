{
  flake.modules.homeManager.fastfetch = {
    programs.fastfetch.enable = true;
  };

  flake.modules.homeManager.desktop =
    { lib, osConfig, ... }:
    lib.mkIf osConfig.apps.fastfetch {
      programs.noctalia.settings.theme.templates.user.fastfetch = {
        input_path = "${./config.jsonc}";
        output_path = "$XDG_CONFIG_HOME/fastfetch/config.jsonc";
      };
    };
}
