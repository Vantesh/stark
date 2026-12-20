{
  flake.modules.homeManager.cava = { osConfig, ... }: {
    programs.cava = {
      enable = true;
      settings.color.theme = "noctalia";
    };
    # The built-in hooks also try to edit the read-only config.
    programs.noctalia.settings.theme.templates.user.cava = {
      input_path = "${osConfig.programs.noctalia.package}/share/noctalia/assets/templates/cava/cava.ini";
      output_path = "$XDG_CONFIG_HOME/cava/themes/noctalia";
      post_hook = "pgrep -ax cava | grep -q -- '-p.*stdin' || pkill -USR1 -x cava || true";
    };
  };
}
