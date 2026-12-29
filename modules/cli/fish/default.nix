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
            src = pkgs.applyPatches {
              inherit (pkgs.fishPlugins.done) src;
              # 1.21.1 through PR #177. Drop when Done ships Umbriel support.
              patches = [
                (pkgs.fetchurl {
                  url = "https://github.com/franciscolourenco/done/compare/998ad4f5fc9cee36c09840a7e635b56428e554f9...b8cdb8130bc8cbdf01c1875f84474167f80adef0.diff";
                  hash = "sha256-cWFsyLf+3BhBFaJtWb7pFpLKfKxUhhz26/6FnreVwq4=";
                })
              ];
            };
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

      programs.noctalia.settings.theme.templates.user.fish = lib.mkIf osConfig.programs.umbriel.enable {
        input_path = "${./fish.theme}";
        output_path = "$XDG_CONFIG_HOME/fish/themes/Noctalia.theme";
        post_hook = "fish -c 'yes | fish_config theme save Noctalia'";
      };
    };
}
