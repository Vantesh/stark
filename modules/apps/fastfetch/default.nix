{
  flake.modules.homeManager.fastfetch = {
    programs.fastfetch.enable = true;
  };

  flake.modules.homeManager.desktop =
    { config, lib, ... }:
    lib.mkIf config.programs.fastfetch.enable {
      programs.noctalia.settings.theme.templates.user.fastfetch = {
        input_path = "${./config.jsonc}";
        output_path = "$XDG_CONFIG_HOME/fastfetch/config.jsonc";
      };
    };
}
