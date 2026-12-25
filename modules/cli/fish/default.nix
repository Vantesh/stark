{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.dataHome}/fish";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.configHome}/fish";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      pins,
      pkgs,
      osConfig,
      lib,
      ...
    }:
    {

      programs.fish = {
        enable = true;
        shellAliases.cp = "cp -i";

        plugins = [
          {
            name = "autopair";
            src = pkgs.fishPlugins.autopair.src;
          }
          {
            name = "done";
            src = pkgs.fishPlugins.done.src;
          }
        ];

        # Only interactive Stark shells have the bat, lez and safe-rm wrappers.
        interactiveShellInit = lib.mkMerge [
          (lib.mkOrder 1400 (builtins.readFile ./interactive.fish))
          (lib.mkAfter ''
            set -p fish_function_path ${./interactive} ${pins.safe-rm}/functions
          '')
        ];
      };

      home.packages = [ pkgs.ouch ];
      xdg.configFile."fish/functions/extract.fish".source = ./functions/extract.fish;

      programs.noctalia.settings.theme.templates.user.fish =
        lib.mkIf (osConfig.programs.umbriel.enable or false)
          {
            input_path = "${./fish.theme}";
            output_path = "$XDG_CONFIG_HOME/fish/themes/Noctalia.theme";
            post_hook = "fish -c 'yes | fish_config theme save Noctalia'";
          };
    };
}
