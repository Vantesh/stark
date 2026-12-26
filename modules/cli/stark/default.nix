{ identity, config, ... }: {
  preservation.preserveAt."/persist".users.${identity.login}.directories = [
    {
      directory = "${config.lib.stark.xdg.stateHome}/stark";
      mode = "0700";
    }
    {
      directory = "${config.lib.stark.xdg.stateHome}/tack";
      mode = "0700";
    }
  ];
  home-manager.users.${identity.login} =
    {
      lib,
      osConfig,
      config,
      pkgs,
      ...
    }:
    {
      imports = [
        ./television.nix
      ]
      ++ lib.optional osConfig.programs.umbriel.enable {
        programs.noctalia.settings = {
          plugins.enabled = [ "dmopp/nixos-updates" ];
          plugin_settings."dmopp/nixos-updates" = {
            panel_placement = "floating";
            panel_position = "auto";
            details_position = "auto";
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
        desktop.bindings."Super+U" = "noctalia msg plugin dmopp/nixos-updates:service all update";
      };
      home.sessionVariables.NH_OS_FLAKE = config.lib.stark.checkout;
      home.packages = [
        pkgs.tack
        (import ./package.nix {
          inherit pkgs;
          inherit (config.lib.stark) checkout;
        })
      ];
    };
}
