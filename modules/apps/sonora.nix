{
  pins,
  lib,
  ...
}:
{
  perSystem = { system, ... }: {
    packages.sonora = pins.sonora.packages.${system}.default;
  };

  flake.modules.nixos.desktopPolicy = { config, ... }: {
    nix.settings = lib.mkIf config.apps.sonora {
      extra-substituters = [ "https://sonora.cachix.org" ];
      extra-trusted-public-keys = [
        "sonora.cachix.org-1:qbPeDsvZPbwUWHpQS5Oe0bjz5oHAVscHem+MCzwrc9Q="
      ];
    };
  };

  flake.modules.homeManager.sonora =
    { config, ... }:
    let
      inherit (config.fonts.fontconfig.defaultFonts) sansSerif;
    in
    {
      imports = [ pins.sonora.homeManagerModules.default ];
      # The activation hook merges declared settings into the user's TOML.
      persist.directories = [
        "${config.xdg.configHome}/sonora"
        "${config.xdg.dataHome}/sonora"
      ];
      programs.sonora = {
        enable = true;
        settings = {
          general.font = lib.mkIf (sansSerif != [ ]) (builtins.head sansSerif);
          appearance = {
            theme = "noctalia";
            adaptive_theme = false;
          };
        };
      };
      xdg.mimeApps.defaultApplications."x-scheme-handler/spotify" = "sonora.desktop";
      # TODO: Switch to Noctalia's Sonora community template once its hook supports settings.toml.
      programs.noctalia.settings.theme.templates.user.sonora = {
        input_path = "${pins.noctaliaTemplates}/sonora/sonora.json";
        output_path = "$XDG_CONFIG_HOME/sonora/themes/noctalia.json";
      };
      desktop.bindings."Super+M" = {
        command = "sonora";
        description = "Open music player";
      };
      wayland.windowManager.hyprland.settings.window_rule = [
        {
          name = "sonora-idle";
          match.class = "^sonora$";
          idle_inhibit = "focus";
        }
      ];
    };
}
