{ pins, ... }:
{
  flake.modules = {
    nixos.system = { lib, ... }: {
      programs.fish = {
        enable = lib.mkDefault true;
        useBabelfish = true;
        # Keep the interactive listing shortcuts in Home Manager.
        shellAliases = {
          ls = null;
          ll = null;
        };
      };
    };

    homeManager.shell = { config, lib, ... }: {
      imports = [ ./home.nix ];
      # Fish replaces its variables and history by rename.
      persist.directories = [
        "${config.xdg.dataHome}/fish"
        "${config.xdg.configHome}/fish"
      ];
      # Only interactive Stark shells have the bat, lez and safe-rm wrappers.
      programs.fish.interactiveShellInit = lib.mkAfter ''
        set -p fish_function_path ${./interactive} ${pins.safe-rm}/functions
      '';
    };

    homeManager.desktop.programs.noctalia.settings.theme.templates.user.fish = {
      input_path = "${./fish.theme}";
      output_path = "$XDG_CONFIG_HOME/fish/themes/Noctalia.theme";
      post_hook = "fish -c 'yes | fish_config theme save Noctalia'";
    };
  };
}
