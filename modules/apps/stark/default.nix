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
          flake_dir = config.lib.stark.checkout;
          update_command = "stark update";
          terminal = "xdg-terminal-exec --hold --app-id=stark.SystemUpdate --title='Update NixOS pins' --";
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
        description = "Update NixOS pins";
      };
    };

  flake.modules.homeManager.stark =
    {
      config,
      pkgs,
      ...
    }:
    {
      imports = [ ./television.nix ];
      home.sessionVariables.NH_OS_FLAKE = config.lib.stark.checkout;
      persist.directories = [
        "${config.xdg.stateHome}/stark"
        "${config.xdg.stateHome}/tack"
      ];
      home.packages = [
        pkgs.tack
        (import ./package.nix {
          inherit pkgs;
          inherit (config.lib.stark) checkout;
        })
      ];
    };
}
