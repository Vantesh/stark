{ self, ... }:
{
  flake.modules.homeManager.desktop =
    {
      config,
      lib,
      osConfig,
      ...
    }:
    lib.mkIf osConfig.apps.stark {
      programs.noctalia.settings = {
        plugins.enabled = [ "dmopp/nixos-updates" ];
        plugin_settings."dmopp/nixos-updates" = {
          flake_dir = config.home.sessionVariables.NH_OS_FLAKE;
          update_command = "stark update";
          terminal = "xdg-terminal-exec --hold --app-id=stark.SystemUpdate --title='Check NixOS updates' --";
          check_flatpak = false;
        };
        widget.updates = {
          type = "dmopp/nixos-updates:updates";
          glyph = "snowflake";
          hide_when_up_to_date = true;
        };
      };
      desktop.bindings."Super+U" = {
        command = "noctalia msg plugin dmopp/nixos-updates:service all update";
        description = "Check NixOS updates";
      };
    };

  flake.modules.homeManager.stark =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    {
      imports = [ ./television.nix ];
      home.sessionVariables.NH_OS_FLAKE = "${config.home.homeDirectory}/${(lib.importJSON ../../../installer/host.json).checkout}";
      persist.directories = [ "${config.xdg.stateHome}/tack" ];
      home.packages = [
        pkgs.tack
        self.packages.${pkgs.stdenv.hostPlatform.system}.stark
      ];
    };
}
