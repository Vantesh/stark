{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.configHome}/sonora";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.dataHome}/sonora";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      pins,
      config,
      pkgs,
      ...
    }:
    let
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif;
    in
    {
      imports = [ pins.sonora.homeManagerModules.default ];
      # The activation hook merges declared settings into the user's TOML.
      programs.sonora = {
        enable = true;
        package = pkgs.sonora;
        settings = {
          general.font = builtins.head sansSerif;
          # Cap only the inactive player on the secondary display.
          motion.battery_saver = 30;
          appearance = {
            theme = "noctalia";
            adaptive_theme = false;
          };
        };
      };
      xdg.mimeApps.defaultApplications."x-scheme-handler/spotify" = "sonora.desktop";
      programs.noctalia.settings.theme.templates.user.sonora = {
        input_path = "${pins.noctaliaTemplates}/sonora/sonora.json";
        output_path = "$XDG_CONFIG_HOME/sonora/themes/noctalia.json";
      };
      desktop.bindings."Super+M" = "sonora";
    };
}
