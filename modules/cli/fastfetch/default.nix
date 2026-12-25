{ lib, osConfig, ... }: {
  programs.fastfetch.enable = true;

  programs.noctalia.settings.theme.templates.user.fastfetch =
    lib.mkIf osConfig.programs.umbriel.enable
      {
        input_path = "${./config.jsonc}";
        output_path = "$XDG_CONFIG_HOME/fastfetch/config.jsonc";
      };
}
